"""Bot matnlari — faqat o'zbekcha (Mini App ham o'zbekcha)."""

TEXTS: dict[str, str] = {
    "welcome": "Assalomu alaykum, {name}! 🌸\nKorea cosmetics Termiz do'koniga xush kelibsiz.\n"
    "Xarid qilish uchun do'konni oching 👇",
    "open_shop": "🛍 Do'konni ochish",
    "menu_button": "🛍 Do'kon",
    "ask_phone": "Buyurtma berish uchun telefon raqamingizni yuboring — pastdagi tugmani bosing 👇",
    "send_phone": "📱 Raqamni yuborish",
    "phone_saved": "Rahmat! Raqamingiz saqlandi ✅",
    "own_phone_only": "Iltimos, o'z raqamingizni tugma orqali yuboring.",
    "bad_phone": "Raqamni qabul qilib bo'lmadi. Qaytadan urinib ko'ring.",
    "ask_location": "📍 Buyurtma qayerga yetkazilsin?\nTugma orqali hozirgi joylashuvingizni "
    "yuboring yoki boshqa joy uchun 📎 → «Joylashuv» bo'limida xaritadan nuqtani tanlang.",
    "send_location": "📍 Joylashuvni yuborish",
    "location_saved": "✅ Manzil qabul qilindi. Buyurtmada «Yangi manzil»ni tanlang.",
    "back_to_order": "Buyurtmani davom ettirish uchun ilovaga qayting 👇",
    "open_order": "🛍 Buyurtmaga qaytish",
    "help": "Do'konni ochish uchun tugmani bosing 👇",
    "order_confirmed": "✅ #{id} buyurtmangiz tasdiqlandi. Tez orada yetkazib beramiz.",
    "order_delivering": "🚚 #{id} buyurtmangiz qabul qilindi va yetkazilmoqda. To'lov — kuryerga, "
    "naqd yoki karta orqali.",
    "order_delivered": "🎉 #{id} buyurtmangiz yetkazildi. Xaridingiz uchun rahmat!",
    "order_cancelled": "❌ #{id} buyurtmangiz bekor qilindi.{reason}",
    "reason": "\nSabab: {text}",
    "restock": "🔔 Siz yoqtirgan «{name}» yana sotuvda!",
    "view_product": "🛍 Ko'rish",
    "your_id": "🆔 Telegram ID raqamingiz: {id}",
}

# Guruhdagi "Bekor qilish" sabablari (tartibi tugma raqami bilan bog'liq — oxiriga qo'shing)
CANCEL_REASONS = (
    "Masofa uzoq",
    "Mahsulot tugagan",
    "Buyurtmada xatolik bor",
    "Mijoz javob bermadi",
    "Mijoz rad etdi",
)

# Admin guruhi uchun
ADMIN_NEW_ORDER = (
    "🆕 Yangi buyurtma #{id}\n👤 {name}\n📞 {phone}{phone2}\n💰 {total} so'm · {count} ta mahsulot"
    "{location}{comment}\n{link}"
)
ADMIN_CUSTOMER_CANCELLED = "❌ Mijoz #{id} buyurtmani bekor qildi.{reason}"


def money(amount: object) -> str:
    """189000.50 → "189 000,50"; butun bo'lsa kasrsiz."""
    value = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return value.removesuffix(",00")


def t(key: str, **params: str) -> str:
    return TEXTS[key].format(**params) if params else TEXTS[key]
