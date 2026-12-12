# Korea cosmetics Termiz — backend

Telegram Mini App ko'rinishidagi kosmetika do'koni backendi.
Shartnoma: [docs/SPEC.md](docs/SPEC.md) va [docs/API.md](docs/API.md). Kod shu hujjatlar bo'yicha yoziladi.

## Kod qoidalari (buyurtmachi talabi)

- KISS, DRY va Clean Code tamoyillariga qat'iy amal qilinadi.
- Har bir fayl 250–300 qatordan oshmaydi, hujjatlar ham (`wc -l` bilan tekshiriladi).
- Kod hajmi oshsa, faqat zarur bo'lganda yangi papka ochiladi va kod vazifasiga qarab fayllarga ajratiladi.
- Kod ixcham, tushunarli va qayta foydalanishga qulay bo'ladi. Takroriy kod yozilmaydi.
- Keraksiz murakkablik va ortiqcha fayllardan qochiladi.
- Loyiha tuzilmasi tartibli, sodda va kengaytirishga qulay bo'ladi.

## Ish tartibi

- Hujjat, izoh, docstring va xato matnlari o'zbek tilida (lotin, apostrof `'`); identifikatorlar ingliz tilida.
- Qatlamlar: `api → services → models`. Routerda biznes mantiq yo'q, tranzaksiyani servis yopadi.
- Har bosqich oxirida: `pytest` yashil, `ruff check` va `ruff format` toza, fayllar ≤ 300 qator.
- Avval lokal sinov va buyurtmachi roziligi, keyin serverga joylashtirish.
- `.env` dagi maxfiy qiymatlar (bot tokeni, parollar) repoga, logga va hisobotga chiqmaydi.
