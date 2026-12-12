"""Excel (.xlsx) yozish va o'qish: formula, yaroqsiz belgi va "zip bomba"dan himoyalangan.

Ikkala amal ham sinxron (CPU) — chaqiruvchi `asyncio.to_thread` da ishlatadi."""

import io
import zipfile
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any

from fastapi import UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.core.errors import AppError
from app.core.timeutil import TASHKENT

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 50 * 1024 * 1024  # zip ichidagi fayllar jami
MAX_COLUMNS = 30
Column = tuple[str, int]  # sarlavha va ustun kengligi


def _cell(sheet: Any, value: Any) -> Any:
    if isinstance(value, datetime):  # Excel vaqt zonasini bilmaydi — Toshkent vaqti
        return value.astimezone(TASHKENT).replace(tzinfo=None)
    if not isinstance(value, str):
        return value
    value = ILLEGAL_CHARACTERS_RE.sub("", value)
    if not value.startswith("="):
        return value
    cell = WriteOnlyCell(sheet, value=value)
    cell.data_type = "s"  # "=..." formula bo'lib ishlamasin, matn qolsin
    return cell


def write_xlsx(title: str, columns: Sequence[Column], rows: Iterable[Sequence[Any]]) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(title)
    for number, (_, width) in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    sheet.freeze_panes = "A2"
    header = [WriteOnlyCell(sheet, value=name) for name, _ in columns]
    for cell in header:
        cell.font = Font(bold=True)
    sheet.append(header)
    for row in rows:
        sheet.append([_cell(sheet, value) for value in row])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise AppError(413, "file_too_large", "Excel fayl 5 MB dan katta bo'lmasin")
    return data


def _rows(data: bytes, max_rows: int) -> list[tuple[Any, ...]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise AppError(413, "file_too_large", "Fayl ichidagi ma'lumot juda katta")
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        rows = []
        for row in workbook.worksheets[0].iter_rows(max_col=MAX_COLUMNS, values_only=True):
            if len(rows) > max_rows:
                raise AppError(413, "file_too_large", f"Faylda {max_rows} qatordan ko'p bo'lmasin")
            rows.append(row)
        return rows
    finally:
        workbook.close()


def read_xlsx(data: bytes, max_rows: int) -> list[tuple[Any, ...]]:
    """Birinchi varaq qatorlari (1-qator — sarlavha); formula o'rniga hisoblangan qiymat."""
    try:
        return _rows(data, max_rows)
    except AppError:
        raise
    except Exception:  # .xlsx emas yoki buzilgan fayl: zip, XML va openpyxl xatolari
        detail = "Excel (.xlsx) faylni o'qib bo'lmadi"
        raise AppError(415, "unsupported_file_type", detail) from None
