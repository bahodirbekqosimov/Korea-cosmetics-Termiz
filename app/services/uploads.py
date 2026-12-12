"""Fayl yuklash: rasm — darhol WebP o'lchamlari; video — navbatga (worker HLS qiladi)."""

import asyncio
import uuid
import warnings
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.storage import IMAGE_SIZES, media_dir, remove_media_files, source_dir, source_path
from app.models import Media, MediaKind, MediaStatus
from app.services.audit import audit
from app.services.ffmpeg import VideoInfo, probe

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_VIDEO_SECONDS = 10 * 60
CHUNK = 1024 * 1024
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 50_000_000  # undan kattasi "dekompressiya bombasi" deb rad etiladi


def _is_image(path: Path) -> bool:
    try:
        with Image.open(path) as image:
            return image.format in IMAGE_FORMATS
    except (UnidentifiedImageError, OSError):
        return False


def _save_image_sizes(path: Path, target: Path) -> tuple[int, int]:
    """WebP s/m/l (uzun tomoni 300/800/1600, kattalashtirmaydi); EXIF yozilmaydi."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            image = Image.open(path)
            image.load()
        except (UnidentifiedImageError, Image.DecompressionBombWarning, OSError):
            raise AppError(415, "unsupported_file_type", "Rasmni o'qib bo'lmadi") from None
    image = ImageOps.exif_transpose(image)
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGBA")
    target.mkdir(parents=True, exist_ok=True)
    for name, size in IMAGE_SIZES.items():
        copy = image.copy()
        copy.thumbnail((size, size))
        copy.save(target / f"{name}.webp", "WEBP", quality=82, method=4)
    return image.width, image.height


async def _save_stream(file: UploadFile, target: Path, limit: int) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with target.open("wb") as out:
        while chunk := await file.read(CHUNK):
            size += len(chunk)
            if size > limit:
                raise AppError(413, "file_too_large", f"Fayl {limit // 1024 // 1024} MB dan katta")
            out.write(chunk)
    return size


async def _store_image(db: AsyncSession, path: Path, size: int) -> Media:
    if size > MAX_IMAGE_BYTES:
        raise AppError(413, "file_too_large", "Rasm 15 MB dan katta bo'lmasin")
    media = Media(kind=MediaKind.image, status=MediaStatus.ready)
    db.add(media)
    await db.flush()
    try:
        target = media_dir(MediaKind.image, media.id)
        media.width, media.height = await asyncio.to_thread(_save_image_sizes, path, target)
    except AppError:
        remove_media_files(MediaKind.image, media.id)
        raise
    return media


async def _store_video(db: AsyncSession, path: Path, info: VideoInfo) -> Media:
    if info.duration > MAX_VIDEO_SECONDS:
        raise AppError(422, "video_too_long", "Video 10 daqiqadan uzun bo'lmasin")
    media = Media(
        kind=MediaKind.video,
        status=MediaStatus.pending,
        width=info.width,
        height=info.height,
        duration_sec=round(info.duration),
    )
    db.add(media)
    await db.flush()
    await asyncio.to_thread(path.rename, source_path(media.id))  # worker shu yerdan oladi
    return media


async def upload(
    db: AsyncSession, file: UploadFile, staff_id: int | None, allow_video: bool = False
) -> Media:
    """Turi mazmundan aniqlanadi. Video faqat xodimga (`allow_video`)."""
    temp = source_dir() / f"upload-{uuid.uuid4().hex}"
    try:
        size = await _save_stream(file, temp, MAX_VIDEO_BYTES if allow_video else MAX_IMAGE_BYTES)
        if await asyncio.to_thread(_is_image, temp):
            media = await _store_image(db, temp, size)
        elif allow_video and (info := await probe(temp)) is not None:
            media = await _store_video(db, temp, info)
        else:
            allowed = "JPEG, PNG, WebP rasm" + (" yoki MP4, MOV, WebM video" if allow_video else "")
            raise AppError(415, "unsupported_file_type", f"Faqat {allowed}")
    finally:
        temp.unlink(missing_ok=True)
    if staff_id is not None:
        audit(db, staff_id, "media.upload", "media", media.id, {"kind": media.kind})
    await db.commit()
    return media
