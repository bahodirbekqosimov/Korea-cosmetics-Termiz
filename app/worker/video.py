"""Video navbati: `pending` videolarni bittadan HLS'ga aylantiradi (navbat — bazada)."""

import asyncio
import logging
import shutil

from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.core.storage import media_dir, source_path
from app.models import Media, MediaKind, MediaStatus
from app.services.ffmpeg import probe, to_hls

logger = logging.getLogger("worker.video")
POLL_SECONDS = 5


async def _claim() -> int | None:
    async with SessionLocal() as db:
        stmt = (
            select(Media)
            .where(Media.kind == MediaKind.video, Media.status == MediaStatus.pending)
            .order_by(Media.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        media = await db.scalar(stmt)
        if media is None:
            return None
        media.status = MediaStatus.processing
        await db.commit()
        return media.id


async def _finish(media_id: int, **values: object) -> None:
    async with SessionLocal() as db:
        await db.execute(update(Media).where(Media.id == media_id).values(**values))
        await db.commit()


async def process(media_id: int) -> None:
    source, target = source_path(media_id), media_dir(MediaKind.video, media_id)
    try:
        info = await probe(source)
        if info is None:
            raise RuntimeError("Video faylni o'qib bo'lmadi")
        await to_hls(source, target, info)
    except Exception as error:
        logger.exception("Video %s ishlanmadi", media_id)
        shutil.rmtree(target, ignore_errors=True)
        await _finish(media_id, status=MediaStatus.failed, error=str(error)[:500])
        return
    await _finish(
        media_id,
        status=MediaStatus.ready,
        width=info.width,
        height=info.height,
        duration_sec=round(info.duration),
        error=None,
    )
    source.unlink(missing_ok=True)
    logger.info("Video %s tayyor", media_id)


async def requeue_stuck() -> None:
    """Worker to'xtab qolganda yarim qolgan videolar qaytadan navbatga."""
    async with SessionLocal() as db:
        await db.execute(
            update(Media)
            .where(Media.kind == MediaKind.video, Media.status == MediaStatus.processing)
            .values(status=MediaStatus.pending)
        )
        await db.commit()


async def run_forever() -> None:
    await requeue_stuck()
    while True:
        try:
            media_id = await _claim()
        except Exception:
            logger.exception("Video navbatini o'qib bo'lmadi")
            media_id = None
        if media_id is None:
            await asyncio.sleep(POLL_SECONDS)
        else:
            await process(media_id)
