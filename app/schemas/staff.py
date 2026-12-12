"""Xodim: kirish, parol va xodimlar boshqaruvi."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import Role

# Pattern asl qiymatga qo'llanadi, saqlashda kichik harfga o'tadi
Username = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9_.]{3,32}$")
]
Password = Annotated[str, Field(min_length=8, max_length=128)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class StaffLoginIn(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=32)]
    password: str = Field(max_length=128)


class StaffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class StaffTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    staff: StaffOut


class PasswordChangeIn(BaseModel):
    old_password: str = Field(max_length=128)
    new_password: Password


class StaffCreateIn(BaseModel):
    username: Username
    full_name: FullName
    role: Role
    password: Password


class StaffUpdateIn(BaseModel):
    """Faqat yuborilgan maydonlar o'zgaradi; null qiymat qabul qilinmaydi."""

    full_name: FullName = Field(default=None)
    role: Role = Field(default=None)
    is_active: bool = Field(default=None)
    password: Password = Field(default=None)
