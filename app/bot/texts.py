"""Bot matnlari (uz/ru). Til topilmasa o'zbekcha."""

TEXTS: dict[str, dict[str, str]] = {
    "welcome": {
        "uz": "Assalomu alaykum, {name}! 🌸\nKorea cosmetics Termiz do'koniga xush kelibsiz.\n"
        "Xarid qilish uchun do'konni oching 👇",
        "ru": "Здравствуйте, {name}! 🌸\nДобро пожаловать в Korea cosmetics Termiz.\n"
        "Откройте магазин, чтобы выбрать товары 👇",
    },
    "open_shop": {"uz": "🛍 Do'konni ochish", "ru": "🛍 Открыть магазин"},
    "menu_button": {"uz": "🛍 Do'kon", "ru": "🛍 Магазин"},
    "ask_phone": {
        "uz": "Buyurtma berish uchun telefon raqamingizni yuboring — pastdagi tugmani bosing 👇",
        "ru": "Чтобы оформлять заказы, отправьте номер телефона — нажмите кнопку ниже 👇",
    },
    "send_phone": {"uz": "📱 Raqamni yuborish", "ru": "📱 Отправить номер"},
    "phone_saved": {"uz": "Rahmat! Raqamingiz saqlandi ✅", "ru": "Спасибо! Номер сохранён ✅"},
    "own_phone_only": {
        "uz": "Iltimos, o'z raqamingizni tugma orqali yuboring.",
        "ru": "Пожалуйста, отправьте свой номер с помощью кнопки.",
    },
    "bad_phone": {
        "uz": "Raqamni qabul qilib bo'lmadi. Qaytadan urinib ko'ring.",
        "ru": "Не удалось принять номер. Попробуйте ещё раз.",
    },
    "help": {
        "uz": "Do'konni ochish uchun tugmani bosing 👇",
        "ru": "Нажмите кнопку, чтобы открыть магазин 👇",
    },
    "order_confirmed": {
        "uz": "✅ #{id} buyurtmangiz tasdiqlandi. Tez orada yetkazib beramiz.",
        "ru": "✅ Ваш заказ #{id} подтверждён. Скоро доставим.",
    },
    "order_delivering": {
        "uz": "🚚 #{id} buyurtmangiz yo'lda. To'lov — kuryerga, naqd yoki karta orqali.",
        "ru": "🚚 Ваш заказ #{id} в пути. Оплата курьеру — наличными или картой.",
    },
    "order_delivered": {
        "uz": "🎉 #{id} buyurtmangiz yetkazildi. Xaridingiz uchun rahmat!",
        "ru": "🎉 Ваш заказ #{id} доставлен. Спасибо за покупку!",
    },
    "order_cancelled": {
        "uz": "❌ #{id} buyurtmangiz bekor qilindi.{reason}",
        "ru": "❌ Ваш заказ #{id} отменён.{reason}",
    },
    "reason": {"uz": "\nSabab: {text}", "ru": "\nПричина: {text}"},
}

# Admin guruhi uchun (o'zbekcha)
ADMIN_NEW_ORDER = (
    "🆕 Yangi buyurtma #{id}\n👤 {name}\n📞 {phone}{phone2}\n💰 {total} so'm · {count} ta mahsulot"
    "{location}{comment}\n{link}"
)
ADMIN_CUSTOMER_CANCELLED = "❌ Mijoz #{id} buyurtmani bekor qildi.{reason}"


def money(amount: object) -> str:
    """189000.50 → "189 000,50"; butun bo'lsa kasrsiz."""
    value = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return value.removesuffix(",00")


def t(key: str, lang: str, **params: str) -> str:
    text = TEXTS[key].get(lang) or TEXTS[key]["uz"]
    return text.format(**params) if params else text
