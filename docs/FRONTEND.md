# Frontend uchun vazifalar — Korea cosmetics Termiz

Versiya 1.5 · 2026-12-12 · API: `https://api.cosmetics.memortech.uz/api/v1` · Swagger (sinab ko'rish):
https://api.cosmetics.memortech.uz/docs · Maydonlar va xato kodlari: [API.md](API.md) · Qoidalar: [SPEC.md](SPEC.md)

Ikki ilova kerak: **Mini App** (xaridor, Telegram ichida) va **admin panel** (brauzer; admin va operator).
Funksiyalar namunasi — mcosmetic.uz (faqat funksiyalari; nom, matn va rasmlar olinmaydi). Kuryer paneli yo'q,
online to'lov yo'q: to'lov yetkazilganda, naqd yoki karta. Belgilar: 🔒 — mijoz ro'yxatdan o'tgan bo'lishi shart;
**A** — faqat admin, **X** — admin va operator.

## 0. Umumiy qoidalar (ikkala ilova)

| Mavzu | Qoida |
|---|---|
| Manzil | Hamma so'rov `https://api.cosmetics.memortech.uz/api/v1/...`; rasm va video URL'lari javobda to'liq keladi |
| Token | `Authorization: Bearer <access_token>`. Mijozniki 24 soat, xodimniki 12 soat. URL va logga yozilmaydi |
| Til | faqat o'zbekcha (`user.language` doim `uz`); til tanlash yo'q |
| Ro'yxat | `?limit=20&offset=0` → `{"items": [...], "total": N}` — cheksiz aylantirish (infinite scroll) |
| Massiv parametr | takrorlanadi: `brand_ids=1&brand_ids=2` |
| Pul | so'm, JSON son (`189000.5`). Ko'rsatish: `189 000 so'm`, kasr bo'lsa `98 000,50 so'm` |
| Vaqt | ISO 8601, UTC → Toshkent vaqtida (UTC+5) ko'rsatiladi |
| Xato | doim `{"code": "...", "detail": "..."}`: `detail` — foydalanuvchiga ko'rsatiladi, `code` — mantiq uchun |

| code (HTTP) | Frontend nima qiladi |
|---|---|
| `not_authenticated`, `invalid_token` (401) | Mini App — `POST /auth/telegram` ni qayta chaqirib, so'rovni takrorlaydi; admin — login sahifasi |
| `registration_required` (403) | ro'yxatdan o'tish oynasi (Vazifa 2), keyin to'xtagan amal davom etadi |
| `user_blocked` (403) | "Hisobingiz bloklangan" ekrani |
| `insufficient_stock` (409) | `detail` ni ko'rsatib, savatni qayta yuklaydi |
| `rate_limited` (429) | `Retry-After` (soniya) o'tgach qayta urinadi |
| `validation_error` (422) | `detail` ni forma ostida ko'rsatadi |

## 1. Mini App (xaridor)

### Vazifa 1. Ishga tushish va kirish
1. `telegram-web-app.js` ulanadi; `Telegram.WebApp.ready()` va `expand()`.
2. `POST /auth/telegram` `{"init_data": Telegram.WebApp.initData}` → `{access_token, expires_in, user: Me}`.
   Mijoz shu zahoti avtomatik yaratiladi — ko'rish uchun ro'yxatdan o'tish shart emas.
3. 401 kelsa — 2-qadam qayta. `invalid_init_data` (initData 24 soatdan eski) — "Ilovani qayta oching".
4. Til faqat o'zbekcha — bot xabarlari ham o'zbekcha.
5. Havolalar: `Telegram.WebApp.initDataUnsafe.start_param` yoki manzildagi `?start=` (bot `/start p_12` dan ochganda):
   `p_12` → 12-mahsulot, `o_1024` → 1024-buyurtma. Ulashish havolasi: `https://t.me/korea_cosmeticsbot?startapp=p_12`.

### Vazifa 2. Ro'yxatdan o'tish (faqat kerak bo'lganda)
Like, savatga qo'shish, buyurtma yoki sharh bosilganda `user.is_registered == false` bo'lsa (yoki 403
`registration_required` kelsa) — ro'yxatdan o'tish oynasi:
1. **Telefon** (`user.phone` bo'sh bo'lsa): `Telegram.WebApp.requestContact()` → kontakt botga boradi, bot saqlaydi.
   Ilova `GET /me` ni 1 s oraliq bilan 5 marta so'rab, `phone` paydo bo'lganini tekshiradi. SMS kerak emas.
2. **Forma** → `PATCH /me` `{"full_name", "phone2", "location": {"latitude", "longitude"}}`:
   - `full_name` — Telegram ismi bilan oldindan to'ldiriladi (2..128 belgi);
   - `phone2` — ikkinchi raqam (`+998...`), asosiysidan farqli; teng bo'lsa 422 `same_phone`;
   - `location` — `Telegram.WebApp.LocationManager` (Bot API 8.0+) yoki xaritadan nuqta tanlash.
3. Javobda `is_registered: true` → to'xtagan amal davom etadi.

### Vazifa 3. Bosh sahifa
- `GET /home` → `banners: [{id, image, link_type, link_id}]`,
  `collections: [{id, title, image, ends_at, products: [ProductCard × 10]}]`.
- Banner bosilganda `link_type`: `product` → mahsulot, `category` → katalog, `brand` → brend ro'yxati,
  `collection` → to'plam, `none` → hech narsa.
- To'plam "Hammasi": `GET /collections/{id}` (sarlavha, rasm) + `GET /products?collection_id={id}`.
- **TOP mahsulotlar** (birinchi blok): `GET /products?sort=top`. Tez filtrlar: narx, "Chegirmadagilar"
  (`discount_min=1`), brend, "Faqat mavjudlar" (`in_stock=true`).

### Vazifa 4. Katalog, filtr va qidiruv
- `GET /categories` — daraxt `[{id, name, image, children}]`; `GET /brands` — `[{id, name, logo}]`.
- Ro'yxat: `GET /products` — `category_id, collection_id, brand_ids, price_min, price_max, discount_min, in_stock,
  q, sort, limit, offset`.
- `sort`: `top` Ommabop · `new` Yangilari · `price_asc` Arzonroq · `price_desc` Qimmatroq · `discount` Chegirma ·
  `rating` Reyting · `name_asc` A–Z · `name_desc` Z–A.
- Filtr paneli: `GET /products/filters?category_id=&q=` → `{price_min, price_max, brands}` (slayder va brendlar).
- **Qidiruv** yozish to'xtagach (~0,5 s) yoki "Qidirish" bosilganda yuboriladi — har harfda emas, aks holda
  tarixga chala so'zlar tushadi. Kirillcha yozilsa ham, xato yozilsa ham topadi.
- **Qidiruv tarixi:** maydon bosilganda `GET /me/searches` (oxirgi 10 ta); "Tozalash" — `DELETE /me/searches`.
- Kartochka (ProductCard): `image` (300 px), `price`, `old_price` (ustidan chizilgan), `discount_percent`
  (`-10%`), `is_new` ("Yangi"), `rating_avg`/`rating_count`, `is_liked` (yurakcha); `in_stock: false` → "Tugagan";
  `colors` — rang doirachalari (4 tagacha); "+" — `PUT /cart/items/{default_variant_id}` (`null` — tugagan).

### Vazifa 5. Mahsulot sahifasi
- `GET /products/{id}` — token bilan yuboring (TOP reyting uchun ko'rish hisoblanadi).
- **Soni:** `stock` — jami qoldiq (kartochkada ham bor: bosh sahifa, ro'yxatlar); rang tanlansa —
  o'sha rangning `variants[].stock`.
- **Ranglar** `variants: [{id, color, color_hex, stock}]` → rang doirachalari; birinchi mavjud rang tanlanadi;
  `stock: 0` → "Tugagan". Rangsiz mahsulotda bitta variant (`color: null`) — tanlov ko'rsatilmaydi.
- **Galereya** `media`: avval tanlangan rangniki (`variant_id` = rang `id`), keyin umumiylari (`variant_id: null`).
  - Rasm: `urls.s` (300 px, kichik), `urls.m` (800 px, sahifa), `urls.l` (1600 px, kattalashtirish).
  - Video: `hls_url` (`.m3u8`) + `poster_url`; iOS'da `<video src>` o'zi o'ynaydi, Android va boshqalarda `hls.js`.
- O'xshashlar: `GET /products/{id}/similar` (10 ta).
- Like 🔒: `POST /products/{id}/like`, `DELETE /products/{id}/like` (204). Sevimlilar — `GET /me/likes`,
  "Xaridlarim" tabi — `GET /me/purchased` (yetkazilgan buyurtmalardagi mahsulotlar).
- Sharhlar: `GET /products/{id}/reviews` → `{items: [{id, rating, text, photos: [{id, url}], author, created_at, is_mine}], total}`;
  umumiy baho — mahsulotdagi `rating_avg` va `rating_count`.
- Sharh yozish 🔒: rasmlar avval `POST /uploads/images` (multipart `file`, ≤ 15 MB, sharhga ≤ 3 ta) → `id`;
  keyin `PUT /products/{id}/review` `{"rating": 1..5, "text", "photo_ids"}`. Bitta mahsulotga bitta sharh
  (qayta yuborilsa yangilanadi); o'chirish — `DELETE /products/{id}/review`.

### Vazifa 6. Savat 🔒
- `GET /cart` → `items: [{variant_id, product_id, name, color, image, price, old_price, quantity, available_qty,
  is_selected, line_total}]`, `summary: {selected_qty, items_total, discount, total}`.
- Qo'shish yoki miqdor: `PUT /cart/items/{variant_id}` `{"quantity": 2}` (1..99; qoldiqdan ko'p bo'lsa 409);
  `{"quantity": 0}` — o'chiradi. Mahsulot sahifasida — tanlangan rangning `id` si yuboriladi.
- Belgilash: `PUT /cart/items/{variant_id}` `{"is_selected": false}`; hammasi — `POST /cart/select` `{"is_selected": true}`.
- Bir nechtasini o'chirish: `DELETE /cart/items?variant_ids=40&variant_ids=41`.
- `available_qty: 0` → "Tugagan" (buyurtmaga kirmaydi). Narx doim joriy. "Yetkazib berish: Surxondaryo bo'ylab bepul".

### Vazifa 7. Buyurtma 🔒
- Rasmiylashtirish: ism, ikki raqam (`GET /me`), izoh (≤ 500 belgi, masalan "3-qavat, 12-xonadon"),
  "To'lov — yetkazilganda, naqd yoki karta orqali".
- **"Qayerga yetkazilsin?"** — ikki tanlov:
  - "🏠 Ro'yxatdan o'tgan manzilim" — `user.location` (xarita ko'rinishi) → `new_location: false`;
  - "📍 Yangi joylashuv" — `Telegram.WebApp.openTelegramLink("https://t.me/korea_cosmeticsbot?start=location")`:
    bot "📍 Joylashuvni yuborish" tugmasini beradi (boshqa joy — 📎 → «Joylashuv» → xaritadan), mijoz yuboradi va
    bot javobidagi "🛍 Buyurtmaga qaytish" bilan ilovaga qaytadi (`?start=checkout`). Ilova `GET /me` ni har 2 s
    so'rab, `delivery_location` (`latitude, longitude, sent_at`) paydo bo'lganini kutadi → `new_location: true`.
- `POST /orders` `{"comment", "new_location"}` → 201 Order. Xatolar: `cart_empty`, `location_required` (yangi
  manzil yuborilmagan), `too_many_active_orders` (bir vaqtda ≤ 2 ta faol buyurtma), `insufficient_stock`,
  `rate_limited` (soatiga 5 ta). Yangi manzil bitta buyurtmada ishlatiladi va `null` bo'ladi.
- Buyurtmalarim: `GET /orders` → `{items: [{id, status, total, items_count, created_at}], total}`;
  batafsil — `GET /orders/{id}`.
- Bekor qilish — faqat `status = new`: `POST /orders/{id}/cancel` `{"reason"}`.
- Holatlar: `new` "Qabul qilindi — operator qo'ng'iroq qiladi" · `confirmed` "Tasdiqlandi" · `delivering` "Yo'lda" ·
  `delivered` "Yetkazildi" · `cancelled` "Bekor qilindi" (`cancel_reason`). Holat o'zgarsa, bot mijozga o'zi yozadi.

### Vazifa 8. Profil
`GET /me` (ism, `photo_url`, raqamlar, lokatsiya), tahrirlash — `PATCH /me`, til, buyurtmalarim, sevimlilar,
qidiruv tarixini tozalash.

## 2. Admin panel (brauzer)

### Vazifa 9. Kirish va rollar
- `POST /admin/auth/login` `{"username", "password"}` → `{access_token, expires_in, staff}`; 401 → login sahifasi.
  Bitta login bilan 15 daqiqada 5 tadan ortiq urinish — 429.
- `GET /admin/me`; parolni almashtirish — `POST /admin/me/password` `{"old_password", "new_password"}` → yangi
  token (eski tokenlar bekor bo'ladi).
- Rollar: `admin` — hammasi; `operator` — bosh sahifa, buyurtmalar, mijozlar, sharhlar. Menyu `staff.role` bo'yicha
  yashiriladi (API baribir 403 qaytaradi).

### Vazifa 10. Buyurtmalar — X (operatorning asosiy ekrani)
- Ro'yxat: `GET /admin/orders?status=&from=&to=&q=` (`from`/`to` — sana, `q` — `#1001` yoki telefon). Har 30 s da
  yoki "Yangilash" tugmasi bilan yangilanadi (yangi buyurtma Telegram guruhiga ham keladi).
- Batafsil: `GET /admin/orders/{id}` — mahsulotlar, mijoz, telefonlar (`tel:` — qo'ng'iroq), xarita
  (`https://maps.google.com/?q={latitude},{longitude}`), izoh.
- Bekor qilish sabablari — `GET /admin/cancel-reasons` (guruh tugmalari bilan bir xil ro'yxat).
- Holat tugmalari — `POST /admin/orders/{id}/status`:

| Joriy holat | Tugmalar | Majburiy maydon |
|---|---|---|
| `new` | Tasdiqlash (`confirmed`), Bekor qilish | bekor qilishda `reason` |
| `confirmed` | Yo'lga chiqdi (`delivering`), Bekor qilish | `courier_name` — ixtiyoriy |
| `delivering` | Yetkazildi (`delivered`), Bekor qilish | `payment_method`: `cash`/`card`; `paid_amount` (standart — `total`) |

- Operator izohi va kuryer: `PATCH /admin/orders/{id}` `{"staff_note", "courier_name"}`.
- Panelda `/orders/{id}` sahifasi bo'lsin: guruhdagi "Yangi buyurtma" xabaridagi havola shu manzilga ochiladi.

### Vazifa 11. Bosh sahifa, mijozlar, sharhlar — X
- `GET /admin/dashboard` → `{new_orders, confirmed, delivering, today_orders, today_revenue}`.
- Mijozlar: `GET /admin/users?q=` (ism, telefon, username) → `{..., is_registered, is_blocked, orders_count,
  delivered_total}`; `GET /admin/users/{id}`; `POST /admin/users/{id}/block` va `.../unblock`.
- Sharhlar: `GET /admin/reviews?product_id=&rating=&is_hidden=`; `POST /admin/reviews/{id}/hide`, `.../unhide`,
  `DELETE /admin/reviews/{id}`.

### Vazifa 12. Katalog — A
- Kategoriyalar: `GET /admin/categories` (tekis ro'yxat — daraxtni `parent_id` bo'yicha yig'ing), `POST`,
  `PATCH /{id}`, `DELETE /{id}`: `{name, parent_id, image_id, sort_order, is_active}`; ichi bo'sh bo'lmasa 409 `not_empty`.
- Brendlar: `GET`, `POST`, `PATCH /{id}`, `DELETE /{id}` `/admin/brands`: `{name, logo_id, is_active}`.
- Media: `POST /admin/media` (multipart `file`). Rasm (JPEG/PNG/WebP, ≤ 15 MB) darhol `ready`. Video (mp4/mov/webm,
  ≤ 500 MB, ≤ 10 daqiqa) `pending` → `GET /admin/media/{id}` ni har 3–5 s so'rab, `ready` yoki `failed` (`error`)
  kutiladi. Katta fayl uchun yuklash foizi ko'rsatilsin.
- Mahsulot yaratish: avval media yuklanadi → `POST /admin/products` `{name, description, category_id, brand_id,
  price, old_price, is_active, variants: [{color, color_hex, stock}], media_ids}` (namuna — API.md). Har rangda
  `stock` (soni) **majburiy**; rangsiz mahsulotda bitta variant `{"stock": N}` — formada "Soni" maydoni bo'lsin.
  Ro'yxat va mahsulot sahifasida jami qoldiq — `stock`.
- Tahrirlash: `PATCH /admin/products/{id}`; rang qo'shish — `POST /admin/products/{id}/variants`; rang, qoldiq yoki
  o'chirish (`is_active: false`) — `PATCH /admin/variants/{id}`. Mahsulot va rang o'chirilmaydi — nofaol qilinadi.
- Galereya (tartib, rangga bog'lash, drag-and-drop): `PUT /admin/products/{id}/media`
  `{"items": [{"media_id": 55, "variant_id": null}]}` — ro'yxatda yo'q media o'chadi.
- Ro'yxat: `GET /admin/products?q=&category_id=&brand_id=&is_active=` (nofaollari ham); tanlanganlarning nomlari —
  `?ids=1&ids=2` (to'plam va banner tanlovida).

### Vazifa 13. Vitrina — A
- To'plamlar: `GET`, `POST`, `PATCH /{id}`, `DELETE /{id}` `/admin/collections`: `{title, image_id, starts_at,
  ends_at, show_on_home, sort_order, is_active}`; mahsulotlar va tartibi — `PUT /admin/collections/{id}/products`
  `{"product_ids": [...]}`.
- Bannerlar: `GET`, `POST`, `PATCH /{id}`, `DELETE /{id}` `/admin/banners`: `{image_id, link_type, link_id,
  starts_at, ends_at, sort_order, is_active}`.

### Vazifa 14. Hisobotlar, Excel, audit, xodimlar — A
- Sotuv: `GET /admin/reports/sales?from=&to=` → jami ko'rsatkichlar va kunlik grafik (`days`).
  TOP: `GET /admin/reports/products`. Tugayotganlar: `GET /admin/reports/stock?max_stock=3`.
  Qidiruvlar: `GET /admin/reports/searches?days=7` → `top` va `not_found` (mijoz qidirgan, lekin do'konda yo'q).
- Excel eksport: `GET /admin/export/products`, `GET /admin/export/orders?status=&from=&to=` — `Authorization`
  bilan `fetch` qilib, blob sifatida saqlanadi; fayl nomi `Content-Disposition` sarlavhasida.
- Excel import: `POST /admin/import/products` (multipart `file`). Avval `?dry_run=true` → "N ta qoldiq, M ta narx
  o'zgaradi" → tasdiqlansa `dry_run=false`. 422 bo'lsa `detail` dagi qatorlar ro'yxat qilib ko'rsatiladi.
  Ustunlar qoidasi — API.md, "Excel import".
- Audit: `GET /admin/audit?staff_id=&entity=&entity_id=&from=&to=` — kim, qachon, nima qildi.
- Xodimlar: `GET /admin/staff`, `POST` `{username, full_name, role, password}`,
  `PATCH /admin/staff/{id}` `{full_name, role, is_active, password}`.

### Vazifa 15. Bot va e'lonlar — A
- **Bot adminlari:** `GET /admin/bot-admins`, `POST` `{telegram_id, name}`, `DELETE /admin/bot-admins/{id}`.
  Ular botda `/admin` menyusidan hisobot, Excel fayllar va e'lon yuborishni oladi. Formada izoh: "Telegram ID ni
  botga `/id` yozib bilib olasiz".
- **E'lonlar:** `POST /admin/broadcasts` `{text, image_id}` (rasm — avval `POST /admin/media`) → navbatga.
  Ro'yxat `GET /admin/broadcasts` — holat (`pending` → `sending` → `done` / `cancelled`) va `sent / total`
  progressi (`sending` paytida har 5 s yangilash); botdan yuborilganlari `from_bot: true`.
  To'xtatish — `POST /admin/broadcasts/{id}/cancel`.
- Buyurtmalarni operator Telegram guruhidagi tugmalar bilan ham boshqaradi — panel shu holatni ko'rsatadi.

## 3. Biz uchun muhim (frontend tomonidan kerak)

| # | Nima kerak | Nima uchun |
|---|---|---|
| 1 | Mini App manzili (https) | `WEBAPP_URL`: CORS ruxsati, botdagi "🛍 Do'konni ochish" va menyu tugmasi |
| 2 | Admin panel manzili (https) | `ADMIN_PANEL_URL`: CORS va guruhdagi buyurtma havolasi (`/orders/{id}`) |
| 3 | BotFather'da Mini App sozlash | `t.me/korea_cosmeticsbot?startapp=p_12` havolalari ishlashi uchun (Mini App manzili kiritiladi) |
| 4 | Operatorlar uchun Telegram guruh | bot guruhga qo'shiladi, guruh ID → `ADMIN_CHAT_ID` (yangi buyurtma xabarlari) |
| 5 | Lokal ishlash | CORS faqat 1–2-banddagi manzillarga ochiq: dev-serverda proxy (`/api` → API) yoki dev manzilni bizga ayting |
| 6 | Yangi maydon yoki endpoint kerak bo'lsa | bizga yozing — API.md bilan birga yangilanadi |

Frontendda e'tibor beriladigan narsalar:
- Token va shaxsiy ma'lumot (telefon, ism, lokatsiya) URL, log va analitikaga yozilmasin.
- `requestContact` — Bot API 6.9+, `LocationManager` — 8.0+; eski Telegram uchun xaritadan tanlash qolsin.
- Rasmning kerakli o'lchami olinsin (`s` — ro'yxatda, `m` — sahifada): trafik tejaladi, sahifa tez ochiladi.
- Telegram `BackButton`, `MainButton` va `themeParams` (mavzu ranglari) ishlatilsa, ilova tabiiyroq ko'rinadi.
- Test: admin login alohida (maxfiy) beriladi; xaridor sifatida — o'z Telegram'ingiz bilan @korea_cosmeticsbot orqali.
