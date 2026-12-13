# Korea cosmetics Termiz — API shartnomasi

Versiya 1.9 · 2026-12-13 · Test server: https://api.cosmetics.memortech.uz (`/docs` — Swagger) · Asos: [SPEC.md](SPEC.md) ·
Frontend vazifalari: [FRONTEND.md](FRONTEND.md)

Prefiks `/api/v1`. Avtorizatsiya: `Authorization: Bearer <token>`. Til — faqat o'zbekcha (`language` doim `uz`).
Pul — so'm, JSON son (2 xona kasrgacha). Vaqt — ISO 8601 (UTC). Katta ro'yxatlar: `?limit=20&offset=0` →
`{"items": [...], "total": N}`. Ro'yxat parametrlari takrorlanadi: `brand_ids=1&brand_ids=2`.
Xato: `{"code": "...", "detail": "..."}` (4-bo'lim). Belgilar: 🔒 — ro'yxatdan o'tish shart; (3), (4)... — bosqich.

## 1. Umumiy shakllar

**Me**
```json
{"id": 1, "full_name": "Ali Valiyev", "username": "ali", "phone": "+998901234567",
 "phone2": "+998911112233", "location": {"latitude": 37.2242, "longitude": 67.2783},
 "delivery_location": {"latitude": 37.2301, "longitude": 67.2897, "sent_at": "2026-12-12T09:40:00Z"},
 "photo_url": "https://t.me/i/userpic/320/ali.jpg", "language": "uz", "is_registered": true}
```

**ProductCard** (`old_price`, `image` — `null` bo'lishi mumkin; `is_liked` — token bilan so'ralganda;
`stock` — jami qoldiq (faol ranglar); `colors` — 4 tagacha rang kodi; `default_variant_id` — "+" bir bosishda savatga, tugagan bo'lsa `null`)
```json
{"id": 12, "name": "COSRX Snail 96 Mucin Essence, 100 ml", "brand": {"id": 3, "name": "COSRX"},
 "image": "/media/images/55/s.webp", "price": 189000, "old_price": 210000, "discount_percent": 10,
 "in_stock": true, "stock": 14, "variants_count": 1, "rating_avg": 4.5, "rating_count": 12,
 "is_new": false, "is_liked": false, "colors": ["#C62828", "#EC407A"], "default_variant_id": 40}
```

**Media** (mijozga faqat `ready`; `variant_id = null` — umumiy, aks holda shu rangniki)
```json
{"id": 55, "type": "image", "status": "ready", "variant_id": null,
 "urls": {"s": ".../images/55/s.webp", "m": ".../images/55/m.webp", "l": ".../images/55/l.webp"}}
{"id": 56, "type": "video", "status": "ready", "variant_id": 41,
 "hls_url": ".../videos/56/master.m3u8", "poster_url": ".../videos/56/poster.webp", "duration_sec": 42}
```

**ProductDetail** = ProductCard +
```json
{"description": "...", "category_path": [{"id": 1, "name": "Parvarish"}, {"id": 7, "name": "Yuz uchun"}],
 "variants": [{"id": 40, "color": "Yashil", "color_hex": "#2E7D32", "stock": 14},
              {"id": 41, "color": "Qizil", "color_hex": "#C62828", "stock": 0}],
 "media": ["Media..."]}
```
Rang tanlanganda galereyada avval shu rangning (`variant_id`) mediasi, keyin umumiylari ko'rsatiladi.

**Cart** (4)
```json
{"items": [{"variant_id": 40, "product_id": 12, "name": "...", "color": "Yashil", "image": "...",
            "price": 189000, "old_price": 210000, "quantity": 2, "available_qty": 14,
            "is_selected": true, "line_total": 378000}],
 "summary": {"selected_qty": 2, "items_total": 420000, "discount": 42000, "total": 378000}}
```

**Order** (4)
```json
{"id": 1024, "status": "confirmed",
 "items": [{"product_id": 12, "variant_id": 40, "product_name": "...", "color": "Yashil",
            "price": 189000, "old_price": 210000, "quantity": 2, "image": "..."}],
 "items_total": 420000, "discount": 42000, "total": 378000,
 "full_name": "Ali Valiyev", "phone": "+998901234567", "phone2": "+998911112233",
 "location": {"latitude": 37.2242, "longitude": 67.2783}, "comment": "3-qavat, 12-xonadon",
 "payment_method": null, "paid_amount": null, "cancel_reason": null,
 "created_at": "...", "confirmed_at": "...", "delivering_at": null, "delivered_at": null, "cancelled_at": null}
```

## 2. Mijoz API

### Kirish va ro'yxatdan o'tish

| So'rov | Tana | Javob |
|---|---|---|
| `POST /auth/telegram` | `{"init_data": "<Telegram.WebApp.initData>"}` | `{"access_token", "expires_in", "user": Me}` |
| `GET /me` | — | Me |
| `PATCH /me` | `{full_name?, phone2?, location?: {latitude, longitude}}` | Me. `phone2` asosiy raqamga teng → `same_phone` |

Ro'yxatdan o'tish (🔒 amaldan oldin, `is_registered = false` bo'lsa):
1. `Telegram.WebApp.requestContact()` → kontakt botga boradi → ilova `GET /me` ni 1 s oraliq bilan 5 marta
   so'rab, `phone` paydo bo'lganini tekshiradi.
2. `PATCH /me` — `full_name`, `phone2`, `location` → `is_registered: true`.

**Yetkazish manzili** (buyurtmada tanlanadi): ro'yxatdagi `location` yoki bot orqali yuborilgan yangi
`delivery_location`. Yangisi uchun ilova `Telegram.WebApp.openTelegramLink("https://t.me/<bot>?start=location")`
ni chaqiradi → bot joylashuvni so'raydi → mijoz yuboradi → `GET /me` da `delivery_location` paydo bo'ladi →
`POST /orders {"new_location": true}`. Yangi manzil bitta buyurtmada ishlatiladi va `null` bo'ladi.

Havola: `https://t.me/<bot>?startapp=p_12` (mahsulot), `o_1024` (buyurtma) — `initData.start_param` da;
bot orqali (`/start p_12`) ochilganda Mini App manziliga `?start=p_12` qo'shiladi.

### Katalog (token shart emas)

| So'rov | Javob |
|---|---|
| `GET /categories` | daraxt: `[{id, name, image, children: [...]}]`, faqat ko'rinadiganlari |
| `GET /brands` | `[{id, name, logo}]`, alifbo tartibida |
| `GET /products` | `{items: [ProductCard], total}` |
| `GET /products/filters` | `{price_min, price_max, "brands": [{id, name}]}` |
| `GET /products/{id}` | ProductDetail. Token bilan ochilsa TOP balliga +1 (mijoz × mahsulot × kun — 1 marta) |
| `GET /collections/{id}` | `{id, title, image, ends_at}`; mahsulotlari — `GET /products?collection_id=` |
| `GET /products/{id}/similar` | `[ProductCard]`, 10 ta |
| `GET /home` | `{"banners": [...], "collections": [{id, title, image, ends_at, "products": [ProductCard × 10]}]}` |

`GET /products` parametrlari: `q`, `category_id`, `collection_id`, `brand_ids`, `price_min`, `price_max`, `discount_min`,
`in_stock=true`, `sort` (`top` | `new` | `price_asc` | `price_desc` | `name_asc` | `name_desc` | `discount` | `rating`),
`limit`, `offset`. `GET /products/filters` parametrlari: `q`, `category_id`.

**Qidiruv tarixi** (6): token bilan `GET /products?q=` (birinchi sahifa, `offset=0`) so'rovni mijoz tarixiga va
admin statistikasiga yozadi. Shuning uchun so'rovni har harfda emas, mijoz yozishdan to'xtaganda (~0,5 s) yoki
«Qidirish» bosilganda yuboring.

| So'rov | Javob |
|---|---|
| `GET /me/searches` | `["krem", "cosrx"]` — oxirgi 10 ta, yangisi birinchi (token kerak, ro'yxatdan o'tish shart emas) |
| `DELETE /me/searches` | 204 — tarixni tozalash |

### Sevimlilar va sharh

| So'rov | Javob |
|---|---|
| 🔒 `POST /products/{id}/like`, `DELETE /products/{id}/like` | 204 |
| 🔒 `GET /me/likes` | `{items: [ProductCard], total}` |
| `GET /me/purchased` | `{items: [ProductCard], total}` — "Xaridlarim": yetkazilgan buyurtmalardagi mahsulotlar, oxirgisi birinchi |
| `GET /products/{id}/reviews` | `{items: [{id, rating, text, photos: [{id, url}], author, created_at, is_mine}], total}`; tahrirlashda rasm `id` lari `photo_ids` ga |
| 🔒 `PUT /products/{id}/review` | `{rating: 1..5, text?, photo_ids?: [≤ 3]}` → sharh |
| 🔒 `DELETE /products/{id}/review` | 204 |
| 🔒 `POST /uploads/images` | multipart `file` (faqat rasm, ≤ 15 MB, kuniga 20 ta) → Media; `id` si `photo_ids` ga |

### Savat va buyurtma

| So'rov | Tana | Javob |
|---|---|---|
| 🔒 `GET /cart` | — | Cart |
| 🔒 `PUT /cart/items/{variant_id}` | `{quantity?: 0..99, is_selected?}` | Cart; 0 — o'chiradi |
| 🔒 `DELETE /cart/items?variant_ids=40&variant_ids=41` | — | Cart |
| 🔒 `POST /cart/select` | `{is_selected}` | Cart — hammasini belgilash yoki belgini olib tashlash |
| 🔒 `POST /orders` | `{comment?, new_location?}` | 201 Order: ism, raqamlar profildan; manzil — ro'yxatdagi (`new_location: false`) yoki bot orqali yuborilgan yangi (`true`) |
| 🔒 `GET /orders`, `GET /orders/{id}` | — | ro'yxat / Order |
| 🔒 `POST /orders/{id}/cancel` | `{reason?}` | Order, faqat `new` |

## 3. Admin API

Hammasi `/admin` ostida, xodim tokeni bilan. **R**: **A** — faqat admin, **X** — admin va operator.

| So'rov | R | Izoh |
|---|---|---|
| `POST /admin/auth/login` | — | `{username, password}` → `{access_token, expires_in, staff}` |
| `GET /admin/me`; `POST /admin/me/password` | X | `{old_password, new_password}` → yangi token, eskilari bekor |
| `GET /admin/staff`; `POST /admin/staff`; `PATCH /admin/staff/{id}` | A | POST `{username, full_name, role, password}`; PATCH `{full_name?, role?, is_active?, password?}` |
| `POST /admin/media` | A | multipart `file` → Media. Rasm (≤ 15 MB) darhol `ready`; video (mp4/mov/webm, ≤ 500 MB, ≤ 10 daqiqa) `pending` |
| `GET /admin/media/{id}` | A | video holati: `pending` → `processing` → `ready` (`hls_url`, `poster_url`) yoki `failed` |
| `DELETE /admin/media/{id}` | A | fayllari bilan; mahsulotning oxirgi mediasi bo'lsa `media_required` |
| `GET /admin/categories`; `POST`; `PATCH /{id}`; `DELETE /{id}` | A | `{name, parent_id?, image_id?, sort_order?, is_active?}`; ro'yxat tekis, nofaollari bilan |
| `GET /admin/brands`; `POST`; `PATCH /{id}`; `DELETE /{id}` | A | `{name, logo_id?, is_active?}`; DELETE faqat bo'sh bo'lsa (rasm yoki logo fayli ham o'chadi; unga havola qilgan banner havolasiz qoladi) |
| `GET /admin/products` | A | `ids` (`ids=1&ids=2`, ≤ 100), `q, category_id, brand_id, is_active, limit, offset` → `{items: [ProductCard + category_id, is_active, stock], total}`; `stock` — faol ranglar qoldig'i jami |
| `POST /admin/products` | A | quyidagi tana → 201 AdminProduct |
| `DELETE /admin/products/{id}` | A | 204 — faqat buyurtma qilinmagan mahsulot (ranglari, rasm va video fayllari, like, sharh, savat, to'plam qatorlari bilan); buyurtmada bo'lsa 409 `has_orders` → `is_active: false` qiling |
| `GET /admin/products/{id}`; `PATCH /admin/products/{id}` | A | PATCH `{name?, description?, category_id?, brand_id?, price?, old_price?, is_active?}` |
| `POST /admin/products/{id}/variants`; `PATCH /admin/variants/{id}` | A | POST `{color?, color_hex?, stock}` — `stock` majburiy; PATCH `{color?, color_hex?, stock?, is_active?}` |
| `PUT /admin/products/{id}/media` | A | `{"items": [{"media_id": 55, "variant_id": null}]}` — galereya tartibi; ro'yxatda yo'qlari o'chadi |
| `GET /admin/collections`; `POST`; `PATCH /{id}`; `DELETE /{id}` | A | DELETE: mahsulotlar o'chmaydi, to'plam rasmi va unga havola qilgan banner havolasi tozalanadi; `{title, image_id?, starts_at?, ends_at?, show_on_home?, sort_order?, is_active?}` |
| `PUT /admin/collections/{id}/products` | A | `{"product_ids": [...]}` — tartib bilan, takrorlar olib tashlanadi |
| `GET /admin/banners`; `POST`; `PATCH /{id}`; `DELETE /{id}` | A | DELETE rasm faylini ham o'chiradi; `{image_id, link_type: collection/category/product/brand/none, link_id?, starts_at?, ends_at?, sort_order?, is_active?}` |
| `GET /admin/reviews` | X | `product_id, rating, is_hidden, limit, offset` |
| `POST /admin/reviews/{id}/hide`, `.../unhide`; `DELETE /admin/reviews/{id}` | X | reyting qayta hisoblanadi |
| `GET /admin/dashboard` | X | `{new_orders, confirmed, delivering, today_orders, today_revenue}` |
| `GET /admin/cancel-reasons` | X | `["Masofa uzoq", ...]` — tayyor bekor qilish sabablari (guruh tugmalari bilan bir xil) |
| `GET /admin/orders` | X | `status, from, to` (sana), `q` (raqam `#1001` yoki telefon), `limit, offset` → AdminOrder = Order + `user_id, courier_name, staff_note, cancelled_by` |
| `GET /admin/orders/{id}`; `PATCH /admin/orders/{id}` | X | PATCH `{staff_note?, courier_name?}` |
| `POST /admin/orders/{id}/status` | X | `{status, payment_method?, paid_amount?, courier_name?, reason?}`: `delivered` uchun `payment_method` (cash/card), `cancelled` uchun `reason` majburiy; mijozga bot xabari |
| `GET /admin/users`; `GET /admin/users/{id}` | X | `q` (ism, telefon, username) → `{..., is_registered, is_blocked, orders_count, delivered_total}` |
| `POST /admin/users/{id}/block`, `.../unblock` | X | bloklangan mijoz → 403 `user_blocked` |
| `GET /admin/reports/sales` | A | `from, to` (standart — oxirgi 30 kun, ≤ 366 kun) → SalesReport (quyida) |
| `GET /admin/reports/products` | A | `from, to, limit` → `[{product_id, name, quantity, revenue, orders}]` — oraliqda yetkazilganlar |
| `GET /admin/reports/stock` | A | `max_stock` (standart 3), `limit, offset` → `{items: [{variant_id, product_id, name, color, stock}], total}` |
| `GET /admin/reports/searches` | A | `days` (1..30, standart 7), `limit` → `{"top": [{query, count}], "not_found": [...]}` |
| `GET /admin/audit` | A | `staff_id, entity, entity_id, from, to, limit, offset` → `{items: [{id, staff: {id, username, full_name} \| null, action, entity, entity_id, details, created_at}], total}` |
| `GET /admin/export/products` | A | `.xlsx`: har rang — bitta qator (nofaollari ham) |
| `GET /admin/export/orders` | A | `status, from, to, q` (ro'yxat filtri kabi) → `.xlsx` |
| `POST /admin/import/products` | A | multipart `file` (.xlsx, ≤ 5 MB, ≤ 5000 qator), `?dry_run=true` → `{rows, stock_changed, price_changed, applied}` |
| `GET /admin/bot-admins`; `POST`; `DELETE /{id}` | A | `{telegram_id, name}` → `{id, telegram_id, name, created_at}`; botdagi `/admin` menyusi shularga ochiq. ID — botdagi `/id` |
| `GET /admin/broadcasts`; `POST`; `POST /{id}/cancel` | A | POST `{text (≤ 4096, rasm bilan ≤ 1024), image_id?}` → `{id, text, image, from_bot, status: pending/sending/done/cancelled, total, sent, failed, created_at, finished_at}` |

```json
POST /admin/products
{"name": "COSRX Lip Tint", "description": "...", "category_id": 7, "brand_id": 3,
 "price": 89000, "old_price": null, "is_active": true,
 "variants": [{"color": "Yashil", "color_hex": "#2E7D32", "stock": 10},
              {"color": "Qizil", "color_hex": "#C62828", "stock": 5}],
 "media_ids": [55, 56, 57]}
```
Har variantda `stock` (omborda nechta) **majburiy** — berilmasa 422. Rangsiz mahsulot: `"variants": [{"stock": 10}]`.
`media_ids` — avval `POST /admin/media` bilan yuklangan, hali hech qayerga bog'lanmagan fayllar (umumiy bo'lib
qo'shiladi; rangga bog'lash — `PUT .../media`). **AdminProduct** = ProductDetail + `category_id`, `brand_id`,
`is_active`, `created_at`, `updated_at`; variant va mediada `is_active`/`status` bilan, nofaollari ham.

**SalesReport** — `orders`: oraliqda yaratilgan buyurtmalar (joriy holati bilan); qolganlari — oraliqda
yetkazilganlar bo'yicha (`revenue` = `paid_amount` yig'indisi); `days` — har kun uchun, grafik chizishga.
```json
{"date_from": "2026-11-13", "date_to": "2026-12-12",
 "orders": {"total": 41, "new": 3, "confirmed": 2, "delivering": 1, "delivered": 31, "cancelled": 4},
 "delivered": 33, "revenue": 7250000, "cash": 5100000, "card": 2150000, "average_check": 219696.97,
 "items_sold": 52, "days": [{"day": "2026-11-13", "orders": 2, "delivered": 1, "revenue": 189000}]}
```

**Excel import** — `GET /admin/export/products` faylini tahrirlab yuklang. Ustunlar sarlavha bo'yicha topiladi
(tartibi va boshqa ustunlar ahamiyatsiz; `Variant ID` shart):
- `Narx`, `Eski narx` — o'zgartirilgani yoziladi (bitta mahsulotning barcha qatorlarida bir xil bo'lsin;
  `Eski narx` bo'sh — chegirma yo'q). Ustun o'chirilsa, narx o'zgarmaydi.
- `Yangi qoldiq` — faqat to'ldirilgan qatorlar; bo'sh — qoldiq o'zgarmaydi. Shu qatordagi `Qoldiq` bazadagiga teng
  bo'lishi shart: eksportdan keyin sotilgan bo'lsa — xato (yangi eksport oling yoki sonni tuzating).
- Birorta xato bo'lsa hech narsa o'zgarmaydi: 422 `validation_error`, `detail` da har xato yangi qatorda
  (`"4-qator: «Qoldiq» son bo'lishi kerak"`, ko'pi bilan 20 ta). Avval `dry_run=true` bilan tekshirish mumkin.
- Javobdagi fayl nomi `Content-Disposition` sarlavhasida (`mahsulotlar-2026-12-12.xlsx`).

## 4. Xato kodlari

| code | HTTP | Qachon |
|---|---|---|
| `validation_error` | 422 | so'rov maydonlari noto'g'ri; Excel importda — xato qatorlar |
| `not_authenticated` | 401 | token yo'q |
| `invalid_token` | 401 | token yaroqsiz, muddati o'tgan yoki bekor qilingan |
| `invalid_init_data` | 401 | `initData` imzosi xato yoki 24 soatdan eski |
| `invalid_credentials` | 401 | login yoki parol xato, yoki xodim nofaol |
| `wrong_password` | 400 | parolni almashtirishda joriy parol xato |
| `user_blocked` | 403 | mijoz bloklangan |
| `forbidden` | 403 | rol yetmaydi yoki token turi mos emas |
| `registration_required` | 403 | amal uchun ro'yxatdan o'tish kerak (4-bo'lim, SPEC) |
| `not_found` | 404 | obyekt yo'q, nofaol yoki unga ruxsat yo'q |
| `same_phone` | 422 | ikkinchi raqam asosiy raqamga teng |
| `invalid_media` | 422 | media topilmadi, boshqa mahsulotga bog'langan yoki variant shu mahsulotniki emas |
| `conflict` | 409 | takrorlangan qiymat (username, brend nomi, rang) |
| `media_required` | 409 | mahsulotda kamida bitta rasm yoki video qolishi kerak |
| `variant_required` | 409 | mahsulotda kamida bitta faol variant qolishi kerak |
| `not_empty` | 409 | kategoriya yoki brendda mahsulot (yoki ichki kategoriya) bor |
| `has_orders` | 409 | mahsulot buyurtmalarda bor — o'chirilmaydi, nofaol qilinadi |
| `self_action` | 409 | admin o'zini o'chirmoqchi yoki rolini pasaytirmoqchi |
| `insufficient_stock` | 409 | omborda yetarli emas (`detail` da mahsulot, rang va mavjud son) |
| `cart_empty`, `too_many_active_orders` | 409 | savatda tanlangan mahsulot yo'q / faol buyurtmalar ≥ 2 |
| `location_required` | 409 | `new_location: true`, lekin yangi manzil bot orqali yuborilmagan |
| `invalid_transition` | 409 | buyurtma holatini bunday o'zgartirib bo'lmaydi |
| `video_limit` | 409 | mahsulotda 3 tadan ortiq video |
| `file_too_large` | 413 | fayl hajmi (yoki Excel qatorlari soni) chegaradan katta |
| `unsupported_file_type` | 415 | fayl turi ruxsat etilmagan yoki .xlsx o'qilmadi |
| `video_too_long` | 422 | video 10 daqiqadan uzun |
| `rate_limited` | 429 | `Retry-After` sarlavhasi bilan |
| `internal_error` | 500 | kutilmagan xato (ichki tafsilot chiqmaydi) |
