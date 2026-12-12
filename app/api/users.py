"""Mijoz: Telegram orqali kirish va profil."""

from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DbSession, client_ip
from app.core.config import get_settings
from app.schemas.users import MeOut, MePatch, TelegramAuthIn, UserTokenOut
from app.services import searches, users

router = APIRouter(tags=["Mijoz: kirish va profil"])


@router.post("/auth/telegram", response_model=UserTokenOut)
async def auth_telegram(body: TelegramAuthIn, request: Request, db: DbSession) -> UserTokenOut:
    token, user = await users.telegram_login(db, body.init_data, client_ip(request))
    return UserTokenOut(
        access_token=token,
        expires_in=get_settings().user_token_ttl,
        user=MeOut.model_validate(user),
    )


@router.get("/me", response_model=MeOut)
async def get_me(user: CurrentUser) -> MeOut:
    return MeOut.model_validate(user)


@router.patch("/me", response_model=MeOut)
async def update_me(body: MePatch, user: CurrentUser, db: DbSession) -> MeOut:
    user = await users.update_profile(db, user, body.model_dump(exclude_unset=True))
    return MeOut.model_validate(user)


@router.get("/me/searches", response_model=list[str])
async def my_searches(user: CurrentUser) -> list[str]:
    """Oxirgi 10 ta qidiruv, yangisi birinchi."""
    return await searches.recent(user.id)


@router.delete("/me/searches", status_code=204)
async def clear_searches(user: CurrentUser) -> None:
    await searches.clear(user.id)
