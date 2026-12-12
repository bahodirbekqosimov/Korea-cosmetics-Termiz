"""Excel: mahsulot va buyurtma eksporti, eksport faylidan qoldiq va narx importi."""

import io
from datetime import datetime

from conftest import API
from factories import put, register, shop, stock
from openpyxl import Workbook, load_workbook

from app.services import excel
from app.services.xlsx import MIME


async def export(client, admin, kind: str, **params) -> Workbook:
    response = await client.get(f"{API}/admin/export/{kind}", params=params, headers=admin)
    assert response.status_code == 200 and response.headers["content-type"] == MIME
    assert "attachment; filename=" in response.headers["content-disposition"]
    return load_workbook(io.BytesIO(response.content))


def values(workbook: Workbook) -> list[list]:
    return [list(row) for row in workbook.active.iter_rows(values_only=True)]


def sheet(*rows: list) -> Workbook:
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    return workbook


async def upload(client, admin, workbook: Workbook, dry_run: bool = False):
    buffer = io.BytesIO()
    workbook.save(buffer)
    files = {"file": ("mahsulotlar.xlsx", buffer.getvalue(), MIME)}
    url = f"{API}/admin/import/products"
    return await client.post(url, params={"dry_run": dry_run}, files=files, headers=admin)


async def test_export_products(client, admin):
    v = await shop(client, admin)
    rows = values(await export(client, admin, "products"))
    assert rows[0] == [name for name, _ in excel.PRODUCT_COLUMNS]
    assert rows[1] == [
        v["tint_id"], v["green"], "Lip Tint", "COSRX", "Makiyaj", "Yashil", True, 50000, 60000, 3, None,
    ]  # fmt: skip
    assert rows[2][5:] == ["Qizil", True, 50000, 60000, 1, None]
    assert rows[3][2:10] == [
        "Krem",
        "Missha",
        "Parvarish / Yuz uchun",
        None,
        True,
        100000.5,
        None,
        5,
    ]


async def test_export_orders(client, admin, user_login, messages):
    v = await shop(client, admin)
    headers = await register(client, user_login)
    formula = '=HYPERLINK("http://example.com","bosing")'
    await client.patch(f"{API}/me", json={"full_name": formula}, headers=headers)
    await put(client, headers, v["green"], quantity=2)
    await client.post(f"{API}/orders", json={"comment": "3-qavat"}, headers=headers)

    workbook = await export(client, admin, "orders", status="new")
    header, row = values(workbook)
    assert header[:3] == ["Buyurtma", "Sana", "Holat"] and isinstance(row[1], datetime)
    assert row[0] == 1001 and row[2] == "Yangi" and row[4] == "+998900001001"
    assert (row[6], row[7], row[10]) == ("Lip Tint (Yashil) × 2", 2, 100000)
    assert row[14] == "https://maps.google.com/?q=37.22,67.27" and row[15] == "3-qavat"
    name = workbook.active.cell(row=2, column=4)
    assert name.value == formula and name.data_type == "s"  # formula emas, oddiy matn
    assert len(values(await export(client, admin, "orders", status="delivered"))) == 1


async def test_import_stock_and_prices(client, admin):
    v = await shop(client, admin)
    workbook = await export(client, admin, "products")
    rows = workbook.active
    rows["K2"] = 10  # Yashil: 3 → 10
    rows["K3"] = "1"  # Qizil: o'zgarmaydi
    rows["H2"] = rows["H3"] = 45000  # Lip Tint narxi — ikkala rangda bir xil
    rows["H4"] = "99 000,5"  # Krem

    preview = await upload(client, admin, workbook, dry_run=True)
    expected = {"rows": 3, "stock_changed": 1, "price_changed": 2}
    assert preview.json() == {**expected, "applied": False} and await stock(v["tint_id"]) == 3
    response = await upload(client, admin, workbook)
    assert response.json() == {**expected, "applied": True}
    tint = (await client.get(f"{API}/admin/products/{v['tint_id']}", headers=admin)).json()
    assert (tint["price"], tint["old_price"], tint["discount_percent"]) == (45000, 60000, 25)
    assert [variant["stock"] for variant in tint["variants"]] == [10, 1]
    cream = (await client.get(f"{API}/admin/products/{v['cream_id']}", headers=admin)).json()
    assert cream["price"] == 99000.5
    log = await client.get(f"{API}/admin/audit", params={"entity": "product"}, headers=admin)
    entry = log.json()["items"][0]
    assert entry["action"] == "product.import"
    assert entry["details"] == {"variants": [v["green"]], "products": [v["tint_id"], v["cream_id"]]}


async def test_import_rejects_bad_rows(client, admin, user_login, messages):
    v = await shop(client, admin)
    workbook = await export(client, admin, "products")
    rows = workbook.active
    rows["J4"] = "ko'p"
    response = await upload(client, admin, workbook)
    assert response.status_code == 422 and response.json()["detail"] == (
        "4-qator: «Qoldiq» son bo'lishi kerak"
    )

    rows["J4"] = 5
    headers = await register(client, user_login)
    await put(client, headers, v["green"], quantity=1)
    await client.post(f"{API}/orders", json={}, headers=headers)  # eksportdan keyin sotildi
    rows["K2"] = 10
    rows["H3"] = 45000
    rows["I4"] = 100000
    detail = (await upload(client, admin, workbook)).json()["detail"].split("\n")
    assert detail == [
        "2-qator: eksportdan keyin qoldiq o'zgargan (3 → 2). «Qoldiq»ga 2 yozib, yangi sonni tekshiring",
        "3-qator: narx shu mahsulotning 2-qatoridagidan farqli",
        "4-qator: old_price narxdan katta bo'lishi kerak (chegirmagacha narx)",
    ]
    assert (
        await stock(v["tint_id"]) == 2 and await stock(v["cream_id"]) == 5
    )  # hech narsa o'zgarmadi

    duplicates = sheet(
        ["Variant ID", "Qoldiq", "Yangi qoldiq"],
        [999, 1, 2],
        [v["cream"], 5, 7],
        [v["cream"], 5, 8],
    )
    assert (await upload(client, admin, duplicates)).json()["detail"].split("\n") == [
        "2-qator: Variant ID 999 topilmadi",
        f"3-qator: Variant ID {v['cream']} takrorlangan",
        f"4-qator: Variant ID {v['cream']} takrorlangan",
    ]
    for workbook, message in (
        (sheet(["Nomi"], ["Krem"]), "«Variant ID» ustuni topilmadi"),
        (sheet(["Variant ID", "Yangi qoldiq"], [v["cream"], 9]), "«Qoldiq» ustunini o'chirmang"),
    ):
        response = await upload(client, admin, workbook)
        assert response.status_code == 422 and message in response.json()["detail"]


async def test_import_file_checks(client, admin, monkeypatch):
    files = {"file": ("narxlar.xlsx", b"bu excel emas", MIME)}
    response = await client.post(f"{API}/admin/import/products", files=files, headers=admin)
    assert response.status_code == 415 and response.json()["code"] == "unsupported_file_type"
    monkeypatch.setattr(excel, "IMPORT_MAX_ROWS", 2)
    response = await upload(client, admin, sheet(["Variant ID"], [1], [2], [3]))
    assert response.status_code == 413 and response.json()["code"] == "file_too_large"
