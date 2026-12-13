"""Admin: kategoriyalar va brendlar; mijoz uchun daraxt va brendlar ro'yxati."""

from conftest import API, bearer
from factories import catalog, create, create_product, upload_image

from app.core.storage import media_dir
from app.models import Role


async def test_category_tree_and_visibility(client, admin):
    ids = await catalog(client, admin)
    tree = (await client.get(f"{API}/categories")).json()
    assert [node["name"] for node in tree] == ["Makiyaj", "Parvarish"]
    assert [child["name"] for child in tree[1]["children"]] == ["Yuz uchun"]

    url = f"{API}/admin/categories/{ids['care']}"
    response = await client.patch(url, json={"is_active": False}, headers=admin)
    assert response.status_code == 200 and response.json()["is_active"] is False
    tree = (await client.get(f"{API}/categories")).json()
    assert [node["name"] for node in tree] == ["Makiyaj"]  # ichki kategoriya ham yashirinadi
    assert len((await client.get(f"{API}/admin/categories", headers=admin)).json()) == 3


async def test_category_parent_rules(client, admin):
    ids = await catalog(client, admin)
    url = f"{API}/admin/categories/{ids['care']}"
    response = await client.patch(url, json={"parent_id": ids["face"]}, headers=admin)
    assert response.status_code == 422 and "parent_id" in response.json()["detail"]
    response = await client.post(
        f"{API}/admin/categories", json={"name": "X", "parent_id": 999}, headers=admin
    )
    assert response.status_code == 422

    response = await client.patch(url, json={"parent_id": ids["makeup"]}, headers=admin)
    assert response.status_code == 200 and response.json()["parent_id"] == ids["makeup"]
    response = await client.patch(url, json={"parent_id": None}, headers=admin)
    assert response.status_code == 200 and response.json()["parent_id"] is None


async def test_delete_only_empty(client, admin):
    ids = await catalog(client, admin)
    response = await client.delete(f"{API}/admin/categories/{ids['care']}", headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "not_empty"
    await create_product(client, admin, ids["face"], ids["cosrx"])
    response = await client.delete(f"{API}/admin/categories/{ids['face']}", headers=admin)
    assert response.status_code == 409
    response = await client.delete(f"{API}/admin/brands/{ids['cosrx']}", headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "not_empty"
    assert (
        await client.delete(f"{API}/admin/categories/{ids['makeup']}", headers=admin)
    ).status_code == 204
    assert (
        await client.delete(f"{API}/admin/brands/{ids['missha']}", headers=admin)
    ).status_code == 204


async def test_category_image(client, admin):
    response = await client.post(
        f"{API}/admin/categories", json={"name": "Parvarish", "image_id": 999}, headers=admin
    )
    assert response.status_code == 422 and response.json()["code"] == "invalid_media"
    image_id = await upload_image(client, admin)
    category = await create(client, admin, "categories", name="Parvarish", image_id=image_id)
    assert category["image"] == f"/media/images/{image_id}/m.webp"
    tree = (await client.get(f"{API}/categories")).json()
    assert tree[0]["image"] == category["image"]


async def test_brands(client, admin):
    await create(client, admin, "brands", name="Missha")
    logo = await upload_image(client, admin)
    cosrx = await create(client, admin, "brands", name="COSRX", logo_id=logo)
    response = await client.post(f"{API}/admin/brands", json={"name": " cosrx "}, headers=admin)
    assert response.status_code == 409 and response.json()["code"] == "conflict"

    await client.patch(
        f"{API}/admin/brands/{cosrx['id']}", json={"is_active": False}, headers=admin
    )
    brands = (await client.get(f"{API}/brands")).json()
    assert brands == [{"id": 1, "name": "Missha", "logo": None}]
    all_brands = (await client.get(f"{API}/admin/brands", headers=admin)).json()
    assert [b["name"] for b in all_brands] == ["COSRX", "Missha"]
    assert all_brands[0]["logo"] == f"/media/images/{logo}/m.webp"


async def test_catalog_admin_only(client, staff_token):
    operator = bearer(await staff_token("operator1", Role.operator))
    for method, path in [("get", "categories"), ("post", "brands"), ("get", "products")]:
        response = await client.request(method, f"{API}/admin/{path}", headers=operator, json={})
        assert response.status_code == 403, path


async def test_delete_category_and_brand_removes_files(client, admin):
    image, logo = await upload_image(client, admin), await upload_image(client, admin, "blue")
    category = await create(client, admin, "categories", name="Vaqtinchalik", image_id=image)
    brand = await create(client, admin, "brands", name="Yangi brend", logo_id=logo)
    banner_image = await upload_image(client, admin, "green")
    await create(
        client,
        admin,
        "banners",
        image_id=banner_image,
        link_type="category",
        link_id=category["id"],
    )
    assert (
        await client.delete(f"{API}/admin/categories/{category['id']}", headers=admin)
    ).status_code == 204
    assert (
        await client.delete(f"{API}/admin/brands/{brand['id']}", headers=admin)
    ).status_code == 204
    assert not media_dir("image", image).exists() and not media_dir("image", logo).exists()
    assert media_dir("image", banner_image).exists()  # bannerning o'z rasmi qoladi
    banner = (await client.get(f"{API}/admin/banners", headers=admin)).json()[0]
    assert banner["link_type"] == "none"
