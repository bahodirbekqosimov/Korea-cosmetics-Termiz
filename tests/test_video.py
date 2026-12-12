"""Video: yuklash → navbat → ffmpeg HLS (360p + 720p) → stream; xatolar."""

import asyncio
import os
import subprocess
from pathlib import Path

import pytest
from conftest import API
from factories import catalog, create, register
from sqlalchemy import update

from app.core.db import SessionLocal
from app.models import Media, MediaStatus
from app.services import uploads
from app.worker import video


def make_video(path: Path, size: str, seconds: int, audio: bool) -> bytes:
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={seconds}:size={size}:rate=25",
    ]
    if audio:
        args += [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-shortest",
            "-c:a",
            "aac",
        ]
    subprocess.run([*args, "-c:v", "libx264", "-preset", "ultrafast", str(path)], check=True)
    return path.read_bytes()


@pytest.fixture(scope="module")
def clips(tmp_path_factory) -> dict[str, bytes]:
    folder = tmp_path_factory.mktemp("clips")
    return {
        "landscape": make_video(folder / "a.mp4", "1280x720", 3, audio=True),
        "portrait": make_video(folder / "b.mp4", "360x640", 2, audio=False),
    }


async def upload_video(client, headers, data: bytes):
    files = {"file": ("video.mp4", data, "video/mp4")}
    return await client.post(f"{API}/admin/media", files=files, headers=headers)


def video_dir(media_id: int) -> Path:
    return Path(os.environ["MEDIA_ROOT"]) / "videos" / str(media_id)


async def test_video_is_queued_converted_and_streamed(client, admin, clips):
    response = await upload_video(client, admin, clips["landscape"])
    assert response.status_code == 201
    queued = response.json()
    assert queued["type"] == "video" and queued["status"] == "pending" and queued["hls_url"] is None

    await video.process(queued["id"])
    ready = (await client.get(f"{API}/admin/media/{queued['id']}", headers=admin)).json()
    assert ready["status"] == "ready" and ready["duration_sec"] == 3
    assert ready["hls_url"] == f"/media/videos/{queued['id']}/master.m3u8"
    master = (video_dir(queued["id"]) / "master.m3u8").read_text()
    assert "RESOLUTION=640x360" in master and "RESOLUTION=1280x720" in master
    source = Path(os.environ["MEDIA_ROOT"]) / "_sources" / f"{queued['id']}.src"
    assert not source.exists()  # asl fayl o'chdi

    playlist = await client.get(ready["hls_url"])
    assert playlist.status_code == 200 and "mpegurl" in playlist.headers["content-type"]
    segment = await client.get(f"/media/videos/{queued['id']}/360p/seg_000.ts")
    assert segment.status_code == 200 and segment.headers["content-type"] == "video/mp2t"
    partial = await client.get(ready["poster_url"], headers={"Range": "bytes=0-9"})
    assert partial.status_code == 206 and len(partial.content) == 10
    assert (await client.get(f"/media/_sources/{queued['id']}.src")).status_code == 404


async def test_portrait_video_without_audio_and_product_cover(client, admin, clips):
    media_id = (await upload_video(client, admin, clips["portrait"])).json()["id"]
    await video.process(media_id)
    master = (video_dir(media_id) / "master.m3u8").read_text()
    assert "RESOLUTION=360x640" in master and "720p" not in master  # kattalashtirilmaydi

    ids = await catalog(client, admin)
    body = {"name": "Video bilan", "category_id": ids["face"], "brand_id": ids["cosrx"], "price": 1}
    product = await create(
        client, admin, "products", **body, variants=[{"stock": 1}], media_ids=[media_id]
    )
    card = (await client.get(f"{API}/products")).json()["items"][0]
    assert card["image"] == f"/media/videos/{media_id}/poster.webp"
    detail = (await client.get(f"{API}/products/{product['id']}")).json()
    assert detail["media"][0]["type"] == "video" and detail["media"][0]["hls_url"]


async def test_video_rules(client, admin, user_login, clips, monkeypatch):
    headers = await register(client, user_login)
    files = {"file": ("v.mp4", clips["portrait"], "video/mp4")}
    response = await client.post(f"{API}/uploads/images", files=files, headers=headers)
    assert response.status_code == 415  # mijoz faqat rasm yuklaydi

    monkeypatch.setattr(uploads, "MAX_VIDEO_SECONDS", 1)
    response = await upload_video(client, admin, clips["portrait"])
    assert response.status_code == 422 and response.json()["code"] == "video_too_long"
    response = await upload_video(client, admin, b"\x00" * 1000)
    assert response.status_code == 415


async def test_failed_and_stuck_videos(client, admin, clips):
    media_id = (await upload_video(client, admin, clips["portrait"])).json()["id"]
    source = Path(os.environ["MEDIA_ROOT"]) / "_sources" / f"{media_id}.src"
    await asyncio.to_thread(source.write_bytes, b"buzilgan fayl")
    await video.process(media_id)
    failed = (await client.get(f"{API}/admin/media/{media_id}", headers=admin)).json()
    assert failed["status"] == "failed"

    async with SessionLocal() as db:
        await db.execute(
            update(Media).where(Media.id == media_id).values(status=MediaStatus.processing)
        )
        await db.commit()
    await video.requeue_stuck()
    assert (await client.get(f"{API}/admin/media/{media_id}", headers=admin)).json()[
        "status"
    ] == "pending"
