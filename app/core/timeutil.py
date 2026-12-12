"""Toshkent vaqti (UTC+5, yozgi vaqt yo'q): "kun" hisoblari shu bo'yicha."""

from datetime import UTC, date, datetime, timedelta, timezone

TASHKENT = timezone(timedelta(hours=5), "Asia/Tashkent")


def now() -> datetime:
    return datetime.now(UTC)


def tashkent_date(moment: datetime | None = None) -> date:
    return (moment or now()).astimezone(TASHKENT).date()


def day_start(day: date) -> datetime:
    """Toshkent kunining boshlanishi (00:00)."""
    return datetime.combine(day, datetime.min.time(), TASHKENT)


def next_tashkent_midnight(moment: datetime | None = None) -> datetime:
    return day_start(tashkent_date(moment) + timedelta(days=1))
