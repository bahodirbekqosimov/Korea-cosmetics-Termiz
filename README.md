# Korea cosmetics Termiz — backend

Telegram Mini App ko'rinishidagi kosmetika do'konining backendi: REST API, Telegram bot va fon worker.
Xaridor botdan do'konni ochadi, mahsulotlarni ko'radi va buyurtma beradi; to'lov — yetkazilganda (naqd yoki karta).

- Katalog: kategoriyalar, brendlar, rang variantlari (har rangning o'z qoldig'i va rasmlari), filtr, qidiruv
- TOP mahsulotlar: sotib olish +5, like +2, ko'rish +1 ball; har ball 15 kun yashaydi
- Savat, buyurtma, holatlar (operator boshqaradi), bot xabarlari
- Video: yuklash → ffmpeg HLS (360p/720p) → stream
- Admin: hisobotlar, audit jurnali, Excel eksport va import (qoldiq, narx)

**Hujjatlar:** [docs/XULOSA.md](docs/XULOSA.md) — loyiha xulosasi va frontend uchun qisqa qo'llanma,
[docs/SPEC.md](docs/SPEC.md) — spetsifikatsiya, [docs/API.md](docs/API.md) — API shartnomasi,
[docs/FRONTEND.md](docs/FRONTEND.md) — frontend vazifalari, [CLAUDE.md](CLAUDE.md) — kod qoidalari.
Swagger — ishlayotgan serverda `/docs`.

## Texnologiyalar

Python 3.12+ (3.14 da sinalgan), FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16+ (`pg_trgm`), Redis,
aiogram 3, Pillow, ffmpeg, openpyxl. Testlar: pytest, httpx, fakeredis. Lint: ruff.

## Lokal ishga tushirish

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # DATABASE_URL, JWT_SECRET, BOT_TOKEN ni to'ldiring
alembic upgrade head
python -m app.cli create-admin --username boss --full-name "Ali Valiyev"   # parolni so'raydi
```

| Jarayon | Buyruq |
|---|---|
| API | `uvicorn app.main:app --reload` |
| Bot | `python -m app.bot` |
| Worker (video, 00:00 dagi TOP hisob) | `python -m app.worker` |

## Testlar

```bash
pytest          # `.env` dagi baza nomiga `_test` qo'shilgan baza yaratiladi va o'chiriladi
ruff check . && ruff format --check .
```

## Serverga joylash

Docker (compose'siz): `deploy/server.sh` — PostgreSQL, Redis, API, bot va worker konteynerlari, migratsiya;
`deploy/nginx.sh <domen>` — nginx sayti va Let's Encrypt sertifikati. Maxfiy qiymatlar faqat serverdagi `.env` da.
