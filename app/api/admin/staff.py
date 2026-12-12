"""Admin: xodim kirishi, parol va xodimlar boshqaruvi."""

from fastapi import APIRouter, Request

from app.api.deps import AdminStaff, CurrentStaff, DbSession, client_ip
from app.core.config import get_settings
from app.models import Staff
from app.schemas.staff import (
    PasswordChangeIn,
    StaffCreateIn,
    StaffLoginIn,
    StaffOut,
    StaffTokenOut,
    StaffUpdateIn,
)
from app.services import staff as staff_service

router = APIRouter(tags=["Admin: xodimlar"])


def _token_out(token: str, staff: Staff) -> StaffTokenOut:
    return StaffTokenOut(
        access_token=token,
        expires_in=get_settings().staff_token_ttl,
        staff=StaffOut.model_validate(staff),
    )


@router.post("/auth/login", response_model=StaffTokenOut)
async def login(body: StaffLoginIn, request: Request, db: DbSession) -> StaffTokenOut:
    token, staff = await staff_service.login(db, body.username, body.password, client_ip(request))
    return _token_out(token, staff)


@router.get("/me", response_model=StaffOut)
async def get_me(staff: CurrentStaff) -> StaffOut:
    return StaffOut.model_validate(staff)


@router.post("/me/password", response_model=StaffTokenOut)
async def change_password(
    body: PasswordChangeIn, staff: CurrentStaff, db: DbSession
) -> StaffTokenOut:
    token = await staff_service.change_password(db, staff, body.old_password, body.new_password)
    return _token_out(token, staff)


@router.get("/staff", response_model=list[StaffOut])
async def list_staff(_: AdminStaff, db: DbSession) -> list[StaffOut]:
    return [StaffOut.model_validate(item) for item in await staff_service.list_staff(db)]


@router.post("/staff", response_model=StaffOut, status_code=201)
async def create_staff(body: StaffCreateIn, admin: AdminStaff, db: DbSession) -> StaffOut:
    return StaffOut.model_validate(await staff_service.create_staff(db, body, admin.id))


@router.patch("/staff/{staff_id}", response_model=StaffOut)
async def update_staff(
    staff_id: int, body: StaffUpdateIn, admin: AdminStaff, db: DbSession
) -> StaffOut:
    changes = body.model_dump(exclude_unset=True)
    return StaffOut.model_validate(await staff_service.update_staff(db, admin, staff_id, changes))
