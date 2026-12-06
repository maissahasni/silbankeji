"""Turn a reply into something an Arabic text-to-speech voice can read aloud.

Browser Arabic voices cannot read Arabizi, and many of them skip Latin letters altogether, so a reply that
says "20 DT l Hedi" would be spoken as silence. Every template in phrases.py exists in Arabic script;
this module takes that version and fixes the three things voices get wrong:

* amounts, said the way Tunisians say them: 42,3 DT becomes "42 دينار و300 مليم" (never "42.3 DT"),
* brand and service words (Confirmi, STEG, Ooredoo, QR),
* names, from the directory aliases, with a simple phonetic fallback for anyone who registers later.
"""
from __future__ import annotations

import re

from app.catalog import MERCHANT_ALIASES, PERSON_ALIASES

_ARABIC = re.compile(r"[؀-ۿ]")

# Words that appear in replies. Longer phrases first, so "cash in" wins over "cash".
_WORDS: dict[str, str] = {
    "tunisie telecom": "تونس تيليكوم", "cash in": "كاش إن", "cash out": "كاش آوت", "kashy ops": "كاشي أوبس",
    "confirmi": "كونفيرمي", "confirmer": "كونفيرمي", "annuler": "أنيلي", "silbankeji": "سلبنكجي", "kashy": "كاشي",
    "steg": "ستاغ", "sonede": "سونيد", "ooredoo": "أوريدو", "orange": "أورنج", "telecom": "تيليكوم",
    "atelier": "أتيليي", "cantine": "كانتين", "qr": "كيو آر", "pin": "بين", "score": "سكور", "wallet": "واليت",
    "premium": "بريميوم", "pub": "بوب", "quiz": "كويز", "code": "كود", "lien": "لين", "app": "أب",
    "sms": "إس إم إس", "ok": "أوكي", "vrai": "صحيح", "arnaque": "نصب", "tajriba": "تجربة", "dt": "دينار",
    "demo": "ديمو", "agent": "وكيل", "keychain": "مفتاح", "facture": "فاتورة", "recharge": "شارجي",
}

_NAMES: dict[str, str] = {
    "amine": "أمين", "ines": "إيناس", "mehdi": "مهدي", "nour": "نور", "salma": "سلمى", "ennour": "النور",
    "slim": "سليم", "si": "سي", "haj": "الحاج", "hajja": "الحاجة", "houma": "حومة", "meriem": "مريم",
    "atelier fatma": "أتيليي فاطمة", "cantine ennour": "كانتين النور", "7anout si slim": "حانوت سي سليم", "7anout": "حانوت", "hanout": "حانوت",
}


def _arabic_alias(aliases: list[str]) -> str | None:
    for alias in aliases:
        if _ARABIC.search(alias):
            return alias
    return None


def _build_names() -> dict[str, str]:
    names = dict(_NAMES)
    for display, aliases in {**PERSON_ALIASES, **MERCHANT_ALIASES}.items():
        arabic = _arabic_alias(aliases)
        if arabic:
            names.setdefault(display.lower(), arabic)
            first = display.lower().split()[0]
            if len(display.split()) == 1:
                names.setdefault(first, arabic)
    return names


_NAME_TABLE = _build_names()
_PHRASE_TABLE = dict(sorted({**_WORDS, **_NAME_TABLE}.items(), key=lambda kv: -len(kv[0])))
_LONG_KEYS = [key for key in _PHRASE_TABLE if " " in key or re.search(r"\d", key)]

# Latin letters to Arabic, for a name nobody listed. Long vowels are written so the voice says them.
_DIGRAPHS = [("sh", "ش"), ("ch", "ش"), ("kh", "خ"), ("gh", "غ"), ("th", "ث"), ("dh", "ذ"), ("ou", "و"), ("oo", "و"), ("ee", "ي"), ("ei", "ي"), ("ai", "اي"), ("ay", "اي")]
_LETTERS = {
    "a": "ا", "b": "ب", "c": "ك", "d": "د", "e": "ي", "f": "ف", "g": "ڨ", "h": "ه", "i": "ي", "j": "ج", "k": "ك", "l": "ل",
    "m": "م", "n": "ن", "o": "و", "p": "ب", "q": "ق", "r": "ر", "s": "س", "t": "ت", "u": "و", "v": "ڨ", "w": "و", "x": "كس",
    "y": "ي", "z": "ز",
}


def transliterate(word: str) -> str:
    """Rough Latin-to-Arabic for a name: 'Rami' -> 'رامي'. Good enough to be heard, not a spelling."""
    w = re.sub(r"[^a-z]", "", word.lower())
    out: list[str] = []
    i = 0
    while i < len(w):
        pair = w[i : i + 2]
        match = next((arabic for latin, arabic in _DIGRAPHS if pair == latin), None)
        if match:
            out.append(match)
            i += 2
            continue
        letter = _LETTERS.get(w[i], "")
        if letter and not (out and out[-1] == letter and letter in "اويه"):
            out.append(letter)
        i += 1
    text = "".join(out)
    return text or word


def _money(match: re.Match[str]) -> str:
    sign, dinars, frac = match.group(1), int(match.group(2)), match.group(3)
    mills = int((frac + "000")[:3]) if frac else 0
    if mills == 0:
        said = f"{dinars} دينار"
    elif dinars == 0:
        said = f"{mills} مليم"
    else:
        said = f"{dinars} دينار و{mills} مليم"
    return ("ناقص " if sign else "") + said


def speechify(arabic_text: str) -> str:
    """Arabic-script reply text in, text a Tunisian-Arabic or Arabic voice can say out."""
    text = arabic_text or ""
    text = re.sub(r"[*_`#•→←…]+", " ", text)
    text = re.sub(r"(?<=\d)[  ](?=\d{3}(?!\d))", "", text)  # 1 250 DT -> 1250 DT
    text = re.sub(r"(-?)(\d+)(?:[.,](\d{1,3}))?\s*(?:DT|TND)(?![A-Za-z])", _money, text)
    text = re.sub(r"(\d+)\s*%", r"\1 بالمية", text)
    for key in _LONG_KEYS:
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", _PHRASE_TABLE[key], text, flags=re.IGNORECASE)

    def word(match: re.Match[str]) -> str:
        token = match.group(0)
        return _PHRASE_TABLE.get(token.lower()) or transliterate(token)

    text = re.sub(r"[A-Za-z][A-Za-z'’\-]*", word, text)
    return re.sub(r"\s+", " ", text).strip()
