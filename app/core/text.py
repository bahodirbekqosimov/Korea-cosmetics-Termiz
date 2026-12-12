"""Qidiruv uchun matnni normallashtirish: kichik harf, kirill → lotin, apostrofsiz, so'ng
o'xshash tovushlar birlashadi (c → k, x → ks): "косркс" ham, "COSRX" ham — "kosrks"."""

_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}  # fmt: skip
_APOSTROPHES = {char: "" for char in "'`ʻʼ‘’"}
_TABLE = str.maketrans(_CYRILLIC | _APOSTROPHES)
_FOLD = str.maketrans({"c": "k", "x": "ks"})  # translitdan keyin (ч → ch → kh ham bir xil)


def search_key(*parts: str | None) -> str:
    """`"Крем  COSRX"` → `"krem kosrks"`; `"Go'zallik"` → `"gozallik"`."""
    text = " ".join(part for part in parts if part).lower().translate(_TABLE).translate(_FOLD)
    return " ".join(text.split())
