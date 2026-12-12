"""ffprobe/ffmpeg: videoni tekshirish va HLS'ga (360p + 720p, 4 s segment) aylantirish."""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

VIDEO_FORMATS = {"mov", "mp4", "webm", "matroska"}
RENDITIONS = ((360, 800_000), (720, 2_500_000))  # qisqa tomon (px), video bitreyt
AUDIO_BITRATE = 128_000
SEGMENT_SECONDS = 4


@dataclass
class VideoInfo:
    width: int  # ekranda ko'rinadigan o'lcham (telefon burilishi hisobga olingan)
    height: int
    duration: float


async def run(*args: str) -> bytes:
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await process.communicate()
    if process.returncode != 0:
        raise RuntimeError(err.decode(errors="ignore")[-500:] or f"{args[0]} xatosi")
    return out


def _rotation(stream: dict) -> int:
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            return abs(int(side["rotation"])) % 360
    return abs(int(stream.get("tags", {}).get("rotate", 0))) % 360


async def probe(path: Path) -> VideoInfo | None:
    """Video bo'lmasa yoki format ruxsat etilmagan bo'lsa — None."""
    try:
        raw = await run(
            "ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format",
            str(path),
        )  # fmt: skip
    except RuntimeError:
        return None
    data = json.loads(raw)
    formats = set(data.get("format", {}).get("format_name", "").split(","))
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None or not formats & VIDEO_FORMATS:
        return None
    width, height = int(video["width"]), int(video["height"])
    if _rotation(video) in (90, 270):
        width, height = height, width
    duration = float(data["format"].get("duration") or video.get("duration") or 0)
    return VideoInfo(width, height, duration)


def scaled(info: VideoInfo, short_side: int) -> tuple[int, int]:
    """Qisqa tomoni `short_side` (kattalashtirmaydi), nisbat saqlanadi, o'lchamlar juft."""
    if info.width >= info.height:
        height = min(short_side, info.height) // 2 * 2
        return round(info.width * height / info.height / 2) * 2, height
    width = min(short_side, info.width) // 2 * 2
    return width, round(info.height * width / info.width / 2) * 2


async def to_hls(source: Path, target: Path, info: VideoInfo) -> None:
    """`target/master.m3u8`, `target/{360p,720p}/index.m3u8` + segmentlar, `target/poster.webp`."""
    short = min(info.width, info.height)
    renditions = [r for r in RENDITIONS if r[0] <= short] or [RENDITIONS[0]]
    playlist = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for side, bitrate in renditions:
        width, height = scaled(info, side)
        folder = target / f"{side}p"
        folder.mkdir(parents=True, exist_ok=True)
        await run(
            "ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source),
            "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"scale={width}:{height}",
            "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main", "-pix_fmt", "yuv420p",
            "-b:v", str(bitrate), "-maxrate", str(bitrate * 107 // 100),
            "-bufsize", str(bitrate * 2),
            "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})",
            "-c:a", "aac", "-b:a", str(AUDIO_BITRATE), "-ac", "2",
            "-f", "hls", "-hls_time", str(SEGMENT_SECONDS), "-hls_playlist_type", "vod",
            "-hls_segment_filename", str(folder / "seg_%03d.ts"), str(folder / "index.m3u8"),
        )  # fmt: skip
        playlist += [
            f"#EXT-X-STREAM-INF:BANDWIDTH={bitrate + AUDIO_BITRATE},RESOLUTION={width}x{height}",
            f"{side}p/index.m3u8",
        ]
    (target / "master.m3u8").write_text("\n".join(playlist) + "\n")
    await run(
        "ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{min(1.0, info.duration / 2):.2f}",
        "-i", str(source), "-frames:v", "1", "-vf", "scale='min(800,iw)':-2",
        str(target / "poster.webp"),
    )  # fmt: skip
