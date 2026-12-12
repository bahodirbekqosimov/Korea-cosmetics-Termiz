"""Yagona xato formati: {"code": "...", "detail": "..."}."""

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Biznes xatosi: HTTP holati, mashina uchun `code` va odam uchun `detail`."""

    def __init__(
        self, status_code: int, code: str, detail: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.headers = headers


def not_found(detail: str = "Topilmadi") -> AppError:
    return AppError(404, "not_found", detail)


def forbidden(detail: str = "Bu amal uchun ruxsat yo'q") -> AppError:
    return AppError(403, "forbidden", detail)


def invalid_token() -> AppError:
    return AppError(401, "invalid_token", "Token yaroqsiz yoki muddati o'tgan")


def user_blocked() -> AppError:
    return AppError(403, "user_blocked", "Hisobingiz bloklangan")


def format_validation_errors(errors: Sequence[Any]) -> str:
    """Pydantic xatolarini `maydon: xabar; ...` ko'rinishiga keltiradi (kiritilgan qiymatsiz)."""
    parts = []
    for error in errors:
        location = [str(part) for part in error["loc"] if part not in ("body", "query", "path")]
        field = ".".join(location) or "so'rov"
        parts.append(f"{field}: {error['msg']}")
    return "; ".join(parts)


_HTTP_CODES = {401: "not_authenticated", 403: "forbidden", 404: "not_found"}


def _response(
    status: int, code: str, detail: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"code": code, "detail": detail}, status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return _response(exc.status_code, exc.code, exc.detail, exc.headers)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        return _response(exc.status_code, code, str(exc.detail), exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _response(422, "validation_error", format_validation_errors(exc.errors()))

    @app.exception_handler(IntegrityError)
    async def integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        return _response(409, "conflict", "Ma'lumotlar ziddiyati: qiymat band yoki bog'liq")

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Kutilmagan xato")
        return _response(500, "internal_error", "Ichki xato")
