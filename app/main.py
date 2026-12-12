"""FastAPI ilovasi: `uvicorn app.main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import register_error_handlers
from app.core.redis import redis
from app.core.storage import media_root


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await redis.aclose()
    await engine.dispose()


async def healthz() -> dict[str, str]:
    return {"status": "ok"}


def create_app() -> FastAPI:
    app = FastAPI(title="Korea cosmetics Termiz API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Retry-After"],  # Excel fayl nomi, 429
    )
    register_error_handlers(app)
    app.include_router(api_router)
    app.add_api_route("/healthz", healthz, methods=["GET"], include_in_schema=False)
    # Rasm va HLS video shu yerdan (Range qo'llanadi); asl fayllar (_sources) ochiq emas
    for folder in ("images", "videos"):
        static = StaticFiles(directory=media_root() / folder, check_dir=False)
        app.mount(f"/media/{folder}", static, name=folder)
    return app


app = create_app()
