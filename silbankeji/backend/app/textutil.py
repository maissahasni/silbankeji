from __future__ import annotations

import re
import unicodedata

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_DIACRITICS = re.compile("[ً-ٰٟـ]")
_ALEF = re.compile("[أإآٱ]")


def normalize(text: str) -> str:
    """Lowercase, drop accents and Arabic diacritics, unify letter forms, keep digits."""
    value = (text or "").translate(_ARABIC_DIGITS)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch) or ch in "ًٌ")
    value = _DIACRITICS.sub("", value)
    value = _ALEF.sub("ا", value)
    value = value.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    value = value.replace("’", "'").replace("`", "'")
    value = value.lower()
    value = re.sub(r"[^\w\s.,'+/:-]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


_UNIT = r"(?:dt|dinar|dinars|dnr|dinar[a-z]*|دينار|دنانير|دت|د\.ت|d)"
_AMOUNT = re.compile(
    rf"(?<![\w.,])(\d{{1,7}}(?:[.,]\d{{1,3}})?)\s*(?:{_UNIT})?(?![\w])",
    re.IGNORECASE,
)

# Spoken numbers, so "ab3ath 3ichrin dinar" and "khalles mya w khamsin dinar" work. Unit required.
_WORD_NUMBERS: dict[str, int] = {
    "wa7ed": 1, "wahed": 1, "wa7da": 1, "zouz": 2, "zouj": 2, "thnin": 2, "tletha": 3, "tlata": 3, "tlatha": 3,
    "arb3a": 4, "arba3a": 4, "khamsa": 5, "sitta": 6, "setta": 6, "sab3a": 7, "tmenya": 8, "tmanya": 8,
    "ts3a": 9, "tis3a": 9, "3achra": 10, "3ashra": 10, "7dhech": 11, "7dach": 11, "tnech": 12, "tnach": 12,
    "tletta3ch": 13, "tlettach": 13, "arb3ata3ch": 14, "arba3tach": 14, "khamsta3ch": 15, "khamstach": 15,
    "setta3ch": 16, "settach": 16, "sba3ta3ch": 17, "sbata3ch": 17, "tmanta3ch": 18, "tmentach": 18,
    "tsa3ta3ch": 19, "tsa3tach": 19, "3ichrin": 20, "3echrin": 20, "3ishrin": 20, "tlatin": 30, "tlethin": 30,
    "arb3in": 40, "arba3in": 40, "khamsin": 50, "sittin": 60, "settin": 60, "sab3in": 70, "tmanin": 80,
    "ts3in": 90, "tis3in": 90, "mya": 100, "mia": 100, "miya": 100, "mitin": 200, "metin": 200, "tlatmya": 300,
    "tlata mya": 300, "arb3mya": 400, "khamsmya": 500, "alf": 1000,
    "واحد": 1, "زوز": 2, "ثلاثه": 3, "تلاثه": 3, "اربعه": 4, "خمسه": 5, "ستّه": 6, "سته": 6, "سبعه": 7, "تمنيه": 8,
    "تسعه": 9, "عشره": 10, "عشرين": 20, "ثلاثين": 30, "تلاتين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60,
    "سبعين": 70, "تمانين": 80, "تسعين": 90, "ميه": 100, "ميتين": 200, "الف": 1000,
}
_HALF = r"(?:nos|noss|nuss|نص|نصف)"
_WORD_NUM_ALT = "|".join(sorted((re.escape(w) for w in _WORD_NUMBERS), key=len, reverse=True))
_WORD_AMOUNT = re.compile(
    rf"(?<![\w])((?:{_WORD_NUM_ALT})(?:\s+(?:w|و)\s+(?:{_WORD_NUM_ALT}))*)\s*{_UNIT}(?:\s+(?:w|و)\s+{_HALF})?(?![\w])",
    re.IGNORECASE,
)
_HALF_ONLY = re.compile(rf"(?<![\w]){_HALF}\s+{_UNIT}(?![\w])", re.IGNORECASE)
_DINAR_AND_HALF = re.compile(rf"(\d{{1,7}})\s*{_UNIT}\s+(?:w|و)\s+{_HALF}(?![\w])", re.IGNORECASE)


def _spoken_value(words: str) -> int:
    total = 0
    for token in re.split(r"\s+(?:w|و)\s+", words.strip()):
        total += _WORD_NUMBERS.get(token.strip(), 0)
    return total


def parse_amounts(text: str) -> list[int]:
    """Every standalone amount in the text, as integer millimes. 20 -> 20000, 2,5 -> 2500, '3ichrin dinar' -> 20000."""
    n = normalize(text)
    found: list[tuple[int, int]] = []
    spans: list[tuple[int, int]] = []
    for match in _DINAR_AND_HALF.finditer(n):  # "5 dinar w nos" = 5,5
        found.append((match.start(), int(match.group(1)) * 1000 + 500))
        spans.append(match.span())
    for match in _WORD_AMOUNT.finditer(n):
        if any(a <= match.start() < b for a, b in spans):
            continue
        value = _spoken_value(match.group(1)) * 1000
        if re.search(rf"(?:w|و)\s+{_HALF}\s*$", match.group(0)):
            value += 500
        if value > 0:
            found.append((match.start(), value))
            spans.append(match.span())
    for match in _HALF_ONLY.finditer(n):
        if not any(a <= match.start() < b for a, b in spans):
            found.append((match.start(), 500))
            spans.append(match.span())
    for match in _AMOUNT.finditer(n):
        if any(a <= match.start() < b for a, b in spans):
            continue
        raw = match.group(1).replace(",", ".")
        whole, _, frac = raw.partition(".")
        millimes = int(whole) * 1000 + (int((frac + "000")[:3]) if frac else 0)
        if millimes > 0:
            found.append((match.start(), millimes))
    found.sort(key=lambda item: item[0])
    return [value for _, value in found]


def first_amount(text: str) -> int | None:
    amounts = parse_amounts(text)
    return amounts[0] if amounts else None


def phone_digits(text: str) -> str | None:
    match = re.search(r"(?<!\d)(?:\+?216)?[\s-]?(\d{8})(?!\d)", (text or "").translate(_ARABIC_DIGITS))
    return match.group(1) if match else None


def contains_phrase(normalized: str, phrase: str) -> bool:
    pattern = rf"(?<![\w]){re.escape(normalize(phrase))}(?![\w])"
    return re.search(pattern, normalized) is not None


def contains_name(normalized: str, alias: str) -> bool:
    """Name match that also accepts the Arabic 'ل' (to) glued to the name."""
    alias_n = normalize(alias)
    if not alias_n:
        return False
    if re.search(r"[؀-ۿ]", alias_n):
        pattern = rf"(?<![\w])(?:لل|ل)?{re.escape(alias_n)}(?![\w])"
    else:
        pattern = rf"(?<![\w]){re.escape(alias_n)}(?![\w])"
    return re.search(pattern, normalized) is not None
