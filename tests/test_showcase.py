"""Home: bannerlar va to'plamlar; admin vitrina boshqaruvi."""

from datetime import UTC, datetime, timedelta

from conftest import API
from factories import catalog, create, create_product, upload_image

from app.core.storage import media_dir


async def setup(client, admin) -> dict:
    ids = await catalog(client, admin)
    first = await create_product(client, admin, ids["face"], ids["cosrx"], "Birinchi")
    second = await create_product(client, admin, ids["face"], ids["cosrx"], "Ikkinchi")
    return {**ids, "first": first["id"], "second": second["id"]}


async def test_home_banners_and_collections(client, admin):
    ids = await setup(client, admin)
    image = await upload_image(client, admin)
    banner = await create(
        client, admin, "banners", image_id=image, link_type="product", link_id=ids["first"]
    )
    assert banner["image"] == f"/media/images/{image}/l.webp"

    new = await create(client, admin, "collections", title="Yangi kelganlar")
    url = f"{API}/admin/collections/{new['id']}/products"
    body = {"product_ids": [ids["second"], ids["first"], ids["second"]]}
    response = await client.put(url, json=body, headers=admin)
    assert response.status_code == 200 and response.json()["product_ids"] == [
        ids["second"],
        ids["first"],
    ]
    await create(client, admin, "collections", title="Bo'sh to'plam")  # mahsulotsiz — ko'rinmaydi
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    expired = await create(client, admin, "collections", title="Tugagan aksiya", ends_at=past)
    await client.put(
        f"{API}/admin/collections/{expired['id']}/products",
        json={"product_ids": [ids["first"]]},
        headers=admin,
    )

    home = (await client.get(f"{API}/home")).json()
    assert [b["link_id"] for b in home["banners"]] == [ids["first"]]
    assert [c["title"] for c in home["collections"]] == ["Yangi kelganlar"]
    assert [p["name"] for p in home["collections"][0]["products"]] == ["Ikkinchi", "Birinchi"]

    listing = (await client.get(f"{API}/products", params={"collection_id": new["id"]})).json()
    assert [p["name"] for p in listing["items"]] == ["Ikkinchi", "Birinchi"]
    assert (await client.get(f"{API}/collections/{new['id']}")).json()["title"] == "Yangi kelganlar"
    assert (await client.get(f"{API}/collections/{expired['id']}")).status_code == 404


async def test_showcase_validation(client, admin):
    ids = await setup(client, admin)
    image = await upload_image(client, admin)
    for body in (
        {"image_id": image, "link_type": "product", "link_id": 999},
        {"image_id": image, "link_type": "category"},
        {"image_id": 999},
    ):
        response = await client.post(f"{API}/admin/banners", json=body, headers=admin)
        assert response.status_code == 422, body
    banner = await create(
        client, admin, "banners", image_id=image, link_type="brand", link_id=ids["cosrx"]
    )
    response = await client.patch(
        f"{API}/admin/banners/{banner['id']}", json={"link_type": "none"}, headers=admin
    )
    assert response.status_code == 200 and response.json()["link_id"] is None

    collection = await create(client, admin, "collections", title="To'plam")
    response = await client.put(
        f"{API}/admin/collections/{collection['id']}/products",
        json={"product_ids": [999]},
        headers=admin,
    )
    assert response.status_code == 422
    response = await client.patch(
        f"{API}/admin/collections/{collection['id']}", json={"is_active": False}, headers=admin
    )
    assert response.status_code == 200 and response.json()["is_active"] is False
    assert (
        await client.delete(f"{API}/admin/collections/{collection['id']}", headers=admin)
    ).status_code == 204
    assert (
        await client.delete(f"{API}/admin/banners/{banner['id']}", headers=admin)
    ).status_code == 204
    assert (await client.get(f"{API}/admin/banners", headers=admin)).json() == []


async def test_delete_collection_and_banner_removes_files(client, admin):
    collection_image, banner_image = (
        await upload_image(client, admin),
        await upload_image(client, admin, "blue"),
    )
    collection = await create(
        client, admin, "collections", title="Vaqtinchalik", image_id=collection_image
    )
    banner = await create(
        client,
        admin,
        "banners",
        image_id=banner_image,
        link_type="collection",
        link_id=collection["id"],
    )
    assert (
        await client.delete(f"{API}/admin/collections/{collection['id']}", headers=admin)
    ).status_code == 204
    assert not media_dir("image", collection_image).exists()
    kept = (await client.get(f"{API}/admin/banners", headers=admin)).json()[0]
    assert (kept["link_type"], kept["link_id"]) == ("none", None)
    assert (
        await client.delete(f"{API}/admin/banners/{banner['id']}", headers=admin)
    ).status_code == 204
    assert not media_dir("image", banner_image).exists()
