# Korea cosmetics Termiz — loyiha xulosasi

2026-12-12 · Backend: https://api.cosmetics.memortech.uz (Swagger — `/docs`) · Bot: @korea_cosmeticsbot ·
Kod: https://github.com/bahodirbekqosimov/Korea-cosmetics-Termiz

Fayl ikki qismdan iborat. **1-qism** — buyurtmachi uchun: backend'da nima qilindi va u nimalarga qodir.
**2-qism** — frontend dasturchi uchun: qaysi ekran qaysi API'ga qanday so'rov yuboradi. Batafsil manbalar:
[API.md](API.md) — barcha maydonlar va xato kodlari, [FRONTEND.md](FRONTEND.md) — vazifalar qadamma-qadam,
[SPEC.md](SPEC.md) — biznes qoidalari.

# 1-qism. Backend

## 1.1. Qisqacha

Sotuvchi Koreyadan kosmetika olib kelib sotadi. Ilova — uning Telegram ichidagi onlayn do'koni: xaridor botdan
do'konni ochadi, sotuvchiga yozmasdan mahsulotlarni ko'radi va buyurtma beradi. To'lov onlayn emas — mahsulot
yetib kelganda kuryerga (naqd yoki karta). Yetkazish Surxondaryo bo'ylab bepul. Kuryer paneli yo'q: operator
mijozga qo'ng'iroq qiladi va buyurtmani admin dashboard'da yoki Telegram guruhidagi tugmalar bilan boshqaradi.

| Ko'rsatkich | Qiymat |
|---|---|
| API endpointlari | 88 ta: mijoz ilovasi uchun 28, admin dashboard uchun 60 |
| Bazadagi jadvallar | 21 ta |
| Avtomatik testlar | 124 ta — hammasi o'tadi; kod tekshiruvi (ruff) toza; har bir fayl ≤ 300 qator |
| Kod hajmi | ~6 700 qator ilova kodi, ~2 300 qator test |
| Texnologiyalar | Python 3.14, FastAPI, PostgreSQL 18, Redis, aiogram 3 (bot), ffmpeg (video), Docker |

## 1.2. Nimalar qilindi

| # | Bosqich | Natija |
|---|---|---|
| 1 | Poydevor va kirish | Telegram orqali kirish, ro'yxatdan o'tish (raqam bot orqali), xodimlar login-paroli, rollar |
| 2 | Katalog | kategoriya, brend, mahsulot, rang variantlari (har rangning qoldig'i va rasmlari), filtr, qidiruv |
| 3 | TOP va sevimlilar | ball bo'yicha TOP, like, sharh (rasm bilan), bosh sahifa (bannerlar, to'plamlar) |
| 4 | Savat va buyurtma | savat, qoldiqni band qilish, holatlar, bot xabarlari, mijozlar va buyurtmalar boshqaruvi |
| 5 | Video | yuklash → HLS (360p/720p) → stream |
| 6 | Admin qo'shimchalari | hisobotlar, audit jurnali, Excel eksport/import, qidiruv tarixi |
| 6.1 | Bot boshqaruvi | buyurtma manzili bot orqali, guruh tugmalari, e'lonlar, "yana sotuvda", bot adminlari |
| 7 | Joylashtirish | server, domen va SSL, Docker, operatorlar guruhi, GitHub |

## 1.3. Backend nimalarga qodir

**Xaridor (Mini App):**
- Kirish Telegram orqali, parolsiz; hisob avtomatik yaratiladi. Ko'rish va qidirish uchun ro'yxatdan o'tish shart emas.
- Ro'yxatdan o'tish faqat sevimlilar, savat, buyurtma va sharh uchun: asosiy raqam botga kontakt bo'lib keladi
  (Telegram tasdiqlagan, SMS kerak emas), ikkinchi raqam (boshqa), ism, lokatsiya; profil rasmi Telegram'dan.
- Katalog: kategoriyalar daraxti, brendlar; filtr — kategoriya (ichkilari bilan), brend, narx oralig'i,
  chegirma, faqat mavjudlar, to'plam; 8 xil saralash; qidiruv kirillcha yozuvni va xato yozilganini ham topadi.
- Mahsulot: rang variantlari, har rangning o'z rasmlari; rasmlar 3 o'lchamda, video HLS stream; o'xshash
  mahsulotlar; sharh va reyting (sharhga 3 tagacha rasm).
- TOP: sotib olish +5, like +2, ko'rish +1 (kuniga bir marta) ball; har ball 15 kun yashaydi, kun boshida tushadi.
- Bosh sahifa: bannerlar, to'plamlar ("Yangi kelganlar", "Chegirmalar" kabi), TOP ro'yxat.
- Sevimlilar, oxirgi 10 ta qidiruv tarixi.
- Savat (serverda, rang bo'yicha, belgilab buyurtma qilish, narx doim joriy).
- Buyurtma: qoldiq darhol band qilinadi; bir vaqtda 2 tagacha faol buyurtma; "yangi" holatda bekor qilish.
  Manzil — ro'yxatdagi joy yoki bot orqali yuborilgan yangi joylashuv (shu buyurtma uchun).
- Botdan xabarlar: buyurtma holati, yoqtirgan mahsuloti yana sotuvda, do'kon e'lonlari.

**Admin va operator (dashboard API):**
- Kirish login-parol bilan. Rollar: admin — hammasi; operator — buyurtmalar, mijozlar, sharhlar, bosh sahifa.
- Katalog: kategoriya, brend, mahsulot, ranglar, rasm va video yuklash, galereya tartibi, rangga bog'lash.
- Vitrina: to'plamlar va bannerlar (muddati bilan).
- Buyurtmalar: qidiruv (raqam, telefon), holatlar (tasdiqlash → yo'lga → yetkazildi naqd/karta; sabab bilan bekor
  qilish), operator izohi, kuryer. Mijozlar ro'yxati, bloklash. Sharhlarni yashirish va o'chirish.
- Bosh sahifa raqamlari; hisobotlar: sotuv (kunlik grafik bilan), eng ko'p sotilganlar, tugayotgan qoldiq,
  mijozlar nimani qidirgani va nima topilmagani (nima olib kelish kerakligini ko'rsatadi).
- Excel: mahsulotlar va buyurtmalar eksporti; narx va qoldiq importi (avval tekshirish rejimi bilan).
- Audit jurnali: kim, qachon, nima qildi. Xodimlar, bot adminlari va e'lonlar boshqaruvi.

**Telegram bot:**
- `/start` — salomlashish, do'konni ochish tugmasi, raqam so'rash; kontaktni va joylashuvni qabul qiladi; `/id`.
- Operatorlar guruhi: yangi buyurtma "✅ Qabul qilish / ❌ Bekor qilish" tugmalari bilan. Qabul qilinsa —
  "yetkazilmoqda", keyin "💵 Yetkazildi — naqd / 💳 — karta". Bekor qilish — tayyor sabablar ro'yxatidan.
  Xabardagi holat qatori har o'zgarishda yangilanadi (dashboard'da o'zgartirilsa ham). Kim bosgani — auditda.
- Bot adminlari uchun `/admin` menyusi: 📊 hisobot, 📦 mahsulotlar va 🧾 buyurtmalar Excel fayli, 📢 e'lon yuborish.

**Fon jarayoni (worker):** videoni HLS'ga aylantiradi; har kuni 00:00 da TOP ballni yangilaydi; e'lonlarni
yuboradi (~20 xabar/soniya, to'xtasa davom ettiradi); har 5 daqiqada qayta sotuvga chiqqan mahsulotlarni topib,
ularni yoqtirganlarga xabar beradi.

**Xavfsizlik:** Telegram imzosi tekshiriladi; tokenlar muddatli; ko'p urinishga cheklov (login, buyurtma,
sharh); xodim amallari auditda; maxfiy qiymatlar faqat serverdagi `.env` da; Excel'da formula hujumi va
"zip bomba"dan himoya; CORS faqat ikki ilova manzilidan.

## 1.4. Server va boshqaruv

| | |
|---|---|
| Manzil | https://api.cosmetics.memortech.uz — Let's Encrypt SSL (2027-03-12 gacha, o'zi yangilanadi) |
| Server | Docker konteynerlari: kct-postgres, kct-redis, kct-api, kct-bot, kct-worker; nginx. Joylash — `deploy/server.sh` |
| Frontend | Mini App https://tr-cosmetics.vercel.app · panel https://tr-cosmetics-admin.vercel.app (CORS ochiq) |
| Bot va guruh | @korea_cosmeticsbot (menyu tugmasi Mini App'ni ochadi); buyurtmalar "Korea cosmetics — buyurtmalar" guruhiga |
| Loginlar | admin va frontendchi loginlari `TEST-HISOBLAR.local.txt` faylida (repoga kirmaydi) |
| Test ma'lumotlar | demo katalog: 8 mahsulot (namuna rasmlar, 1 demo video), banner, 2 to'plam; test buyurtmalar #1001–#1003 (bekor qilingan) |

## 1.5. Keyingi qadamlar

1. Frontend joylangan (Vercel) va serverga ulangan — Telegram ichida va panelda birga sinash.
2. BotFather'da Mini App sozlanadi — mahsulot havolalari (`t.me/korea_cosmeticsbot?startapp=p_12`) uchun.
3. Bot adminlari ro'yxati hozir bo'sh: dashboard'dan qo'shiladi (Telegram ID — botdagi `/id`).
4. Ishga tushirishdan oldin demo mahsulotlar va test buyurtmalar o'chiriladi, haqiqiy katalog kiritiladi.
5. Frontendchining so'rovlari bajarilgan; 8-band (like va savat ro'yxatdan o'tmasdan) — buyurtmachi qarori.
   Ixtiyoriy: xususiyat filtrlari, ro'yxatdan o'tish manzilini ham bot orqali olish.

**Qabul qilingan taxminlar:** narx — so'mda, 2 xona kasr bilan; ilova, panel va bot — faqat o'zbekcha;
video — mahsulotga 3 tagacha, 10 daqiqagacha; sotib olish balli faqat yetkazilganda; mijoz faqat "yangi" buyurtmani
bekor qiladi; lokatsiya — xaritadagi nuqta (uy, xonadon — izohda); guruh tugmalarini guruhning istalgan a'zosi bosadi.

# 2-qism. Frontend dasturchi uchun

## 2.1. Umumiy qoidalar

| Mavzu | Qoida |
|---|---|
| API | `https://api.cosmetics.memortech.uz/api/v1/...`; Swagger — `/docs` ("Authorize" ga token qo'yib sinash mumkin) |
| Ilovalar | **Mini App** (Telegram ichida, xaridor) va **admin dashboard** (brauzer; admin va operator) |
| Token | `Authorization: Bearer <token>`: mijozniki 24 soat, xodimniki 12 soat. URL va logga yozilmaydi |
| Til | faqat o'zbekcha (`language` doim `uz`) |
| Ro'yxatlar | `?limit=20&offset=0` → `{"items": [...], "total": N}`; massiv parametr takrorlanadi: `brand_ids=1&brand_ids=2` |
| Pul va vaqt | pul — so'm, son (`189000.5` → "189 000,50 so'm"); vaqt — ISO, UTC → Toshkent vaqtida ko'rsatiladi |
| Rasm va video | rasm `urls.s / m / l` (300 / 800 / 1600 px); video `hls_url` (.m3u8) + `poster_url` — iOS o'zi, boshqalar `hls.js` |
| Xato | doim `{"code", "detail"}`: `detail` — foydalanuvchiga ko'rsatiladi, `code` — mantiq uchun |

| code | Frontend nima qiladi |
|---|---|
| `invalid_token`, `not_authenticated` (401) | Mini App — `POST /auth/telegram` qayta va so'rovni takrorlash; dashboard — login sahifasi |
| `registration_required` (403) | ro'yxatdan o'tish oynasi, keyin to'xtagan amal davom etadi |
| `user_blocked` (403) | "Hisobingiz bloklangan" ekrani |
| `insufficient_stock`, `location_required` (409) | `detail` ni ko'rsatish; savatni yangilash yoki yangi manzilni so'rash |
| `rate_limited` (429) | `Retry-After` soniyadan keyin qayta |

## 2.2. Mini App (xaridor)

| Ekran | So'rovlar | Eslatma |
|---|---|---|
| Ishga tushish | `POST /auth/telegram {init_data}` | `Telegram.WebApp.initData`; havola: `start_param` yoki `?start=` — `p_12` mahsulot, `o_1024` buyurtma, `checkout` |
| Ro'yxatdan o'tish | `Telegram.WebApp.requestContact()` → `GET /me` (1 s × 5); `PATCH /me {full_name, phone2, location}` | faqat like, savat, buyurtma, sharhda; `phone2` asosiysidan farqli |
| Bosh sahifa | `GET /home`, `GET /products?sort=top` | bannerlar (`link_type` bo'yicha o'tish), to'plamlar, TOP |
| Katalog | `GET /categories`, `GET /brands`, `GET /products`, `GET /products/filters` | filtr: `category_id, brand_ids, price_min/max, discount_min, in_stock, collection_id, sort` |
| Qidiruv | `GET /products?q=`; `GET /me/searches`, `DELETE /me/searches` | yozish to'xtagach (~0,5 s) yuboriladi — har harfda emas |
| Mahsulot | `GET /products/{id}`, `GET /products/{id}/similar` | rang tanlansa galereyada avval shu rangning mediasi; `stock: 0` — "Tugagan" |
| Sevimlilar | `POST`/`DELETE /products/{id}/like`, `GET /me/likes`; `GET /me/purchased` | 🔒 like; "Xaridlarim" — yetkazilganlar |
| Sharhlar | `GET /products/{id}/reviews`; `POST /uploads/images` → `PUT /products/{id}/review` | 🔒 yozish; reyting 1–5, 3 tagacha rasm |
| Savat | `GET /cart`, `PUT /cart/items/{variant_id}`, `POST /cart/select`, `DELETE /cart/items` | 🔒 qator = rang; `quantity: 0` — o'chirish |
| Buyurtma | `POST /orders {comment, new_location}`, `GET /orders`, `GET /orders/{id}`, `POST /orders/{id}/cancel` | 🔒 to'lov yetkazilganda; bekor qilish faqat `new` |
| Profil | `GET /me`, `PATCH /me` | ism, ikkinchi raqam, lokatsiya |

**Yetkazish manzili** — buyurtmada "Qayerga yetkazilsin?": "🏠 Ro'yxatdagi manzil" (`new_location: false`)
yoki "📍 Yangi joylashuv": ilova `Telegram.WebApp.openTelegramLink("https://t.me/korea_cosmeticsbot?start=location")`
ni ochadi → bot joylashuvni so'raydi → mijoz yuboradi va "🛍 Buyurtmaga qaytish" bilan ilovaga qaytadi →
`GET /me` da `delivery_location` paydo bo'ladi → `new_location: true`. Yangi manzil bitta buyurtmada ishlatiladi.

**Holatlar:** `new` "Qabul qilindi — operator qo'ng'iroq qiladi" · `confirmed` "Tasdiqlandi" · `delivering` "Yo'lda" ·
`delivered` "Yetkazildi" · `cancelled` "Bekor qilindi" (`cancel_reason`). Holat o'zgarsa, bot mijozga o'zi yozadi.

## 2.3. Admin dashboard

| Sahifa | Rol | So'rovlar |
|---|---|---|
| Kirish | — | `POST /admin/auth/login {username, password}`, `GET /admin/me`, `POST /admin/me/password` |
| Bosh sahifa | X | `GET /admin/dashboard`; grafik — `GET /admin/reports/sales` (faqat A) |
| Buyurtmalar | X | `GET /admin/orders?status=&from=&to=&q=`, `GET`/`PATCH /admin/orders/{id}`, `POST /admin/orders/{id}/status` |
| Mijozlar | X | `GET /admin/users?q=`, `GET /admin/users/{id}`, `POST .../block`, `.../unblock` |
| Sharhlar | X | `GET /admin/reviews`, `POST .../hide`, `.../unhide`, `DELETE /admin/reviews/{id}` |
| Sabablar | X | `GET /admin/cancel-reasons` — bekor qilish sabablari (guruh tugmalari bilan bir xil) |
| Katalog | A | `/admin/categories`, `/admin/brands`, `/admin/products`, `POST /admin/products/{id}/variants`, `PATCH /admin/variants/{id}` |
| Media | A | `POST /admin/media` (rasm darhol, video navbatga → `GET /admin/media/{id}` holati), `PUT /admin/products/{id}/media` — galereya |
| Vitrina | A | `/admin/collections` (+ `PUT .../products`), `/admin/banners` |
| Hisobotlar | A | `GET /admin/reports/sales`, `.../products`, `.../stock`, `.../searches` |
| Excel | A | `GET /admin/export/products`, `GET /admin/export/orders`, `POST /admin/import/products?dry_run=true` |
| Audit, xodimlar | A | `GET /admin/audit`; `GET`/`POST /admin/staff`, `PATCH /admin/staff/{id}` |
| Bot va e'lonlar | A | `/admin/bot-admins` (qo'shish, o'chirish); `POST`/`GET /admin/broadcasts`, `POST .../{id}/cancel` |

**A** — faqat admin, **X** — admin va operator; menyu `staff.role` bo'yicha yashiriladi.

| Buyurtma holati | Tugmalar (`POST /admin/orders/{id}/status`) | Majburiy |
|---|---|---|
| `new` | Tasdiqlash (`confirmed`), Bekor qilish (`cancelled`) | bekor qilishda `reason` |
| `confirmed` | Yo'lga chiqdi (`delivering`), Bekor qilish | `courier_name` — ixtiyoriy |
| `delivering` | Yetkazildi (`delivered`), Bekor qilish | `payment_method`: `cash` / `card`; `paid_amount` (standart — jami) |

- Excel fayl `Authorization` bilan `fetch` qilinib, blob sifatida saqlanadi; nomi `Content-Disposition` da.
  Import: avval `dry_run=true` → "N ta qoldiq, M ta narx o'zgaradi" → tasdiqlansa haqiqiy yuklash.
- Panelda `/orders/{id}` sahifasi bo'lsin — guruhdagi buyurtma xabaridagi havola shu manzilni ochadi.
- Operatorlar buyurtmani Telegram guruhidagi tugmalar bilan ham boshqaradi — dashboard shu holatni ko'rsatadi.

## 2.4. Frontend jamoasidan kerak

1. Mini App va dashboard manzillari (https) — CORS ruxsati va botdagi tugma uchun shu manzillar serverga yoziladi.
2. Lokal ishlashda CORS yopiq: dev-serverda proxy (`/api` → API manzili) ishlatiladi yoki dev manzilini ayting.
3. Yangi maydon yoki endpoint kerak bo'lsa — yozing: API va hujjat birga yangilanadi.
4. Token, telefon, ism va lokatsiya URL, log va analitikaga yozilmasin.
5. Test: admin login alohida (maxfiy) beriladi; xaridor sifatida — o'z Telegram'ingiz bilan @korea_cosmeticsbot orqali.
