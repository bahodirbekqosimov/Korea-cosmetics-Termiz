"""Telefon raqamini yagona ko'rinishga keltirish (E.164)."""

import re

_PHONE = re.compile(r"^\+\d{8,15}$")


def normalize_phone(raw: str) -> str:
    """`+998901234567` ko'rinishiga keltiradi; 9 xonali raqamga `+998` qo'shiladi."""
    phone = re.sub(r"[\s\-()]", "", raw)
    if re.fullmatch(r"\d{9}", phone):
        phone = "+998" + phone
    elif not phone.startswith("+"):
        phone = "+" + phone
    if not _PHONE.fullmatch(phone):
        raise ValueError("Telefon raqami noto'g'ri")
    return phone
