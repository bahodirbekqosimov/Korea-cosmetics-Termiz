"""Media fayllari: diskdagi joyi va ochiq URL'i."""

import mimetypes
import shutil
from pathlib import Path

from app.core.config import ROOT, get_settings

IMAGE_SIZES = {"s": 300, "m": 800, "l": 1600}

# HLS: tizimdagi mime.types `.ts` ni boshqa turga bog'lab qo'yishi mumkin
mimetypes.add_type("application/vnd.apple.mpegurl", ".m3u8")
mimetypes.add_type("video/mp2t", ".ts")


def media_root() -> Path:
    root = Path(get_settings().media_root)
    return root if root.is_absolute() else ROOT / root


def media_dir(kind: str, media_id: int) -> Path:
    return media_root() / f"{kind}s" / str(media_id)


def media_url(kind: str, media_id: int, name: str) -> str:
    return f"{get_settings().media_base_url.rstrip('/')}/{kind}s/{media_id}/{name}"


def image_url(media_id: int | None, size: str = "m") -> str | None:
    return media_url("image", media_id, f"{size}.webp") if media_id else None


def image_urls(media_id: int) -> dict[str, str]:
    return {size: media_url("image", media_id, f"{size}.webp") for size in IMAGE_SIZES}


def source_dir() -> Path:
    """Yuklangan asl fayllar (video ishlanguncha); ochiq berilmaydi."""
    return media_root() / "_sources"


def source_path(media_id: int) -> Path:
    return source_dir() / f"{media_id}.src"


def remove_media_files(kind: str, media_id: int) -> None:
    shutil.rmtree(media_dir(kind, media_id), ignore_errors=True)
    if kind == "video":
        source_path(media_id).unlink(missing_ok=True)
