"""Rule-based Tunisian Darija understanding (Arabizi and Arabic script) for the no-API-key path.

It only picks an intent and pulls out amounts, a note and a code. Names are resolved later by the
tools against the real directory. All patterns run on normalize()d text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.textutil import first_amount, normalize, phone_digits

_MEMO = re.compile(r"(?:\bmemo\b|\bnote\b|\bnota\b|ملاحظه|رساله)\s*[:：]?\s*(.+)$", re.IGNORECASE | re.DOTALL)
_PL_CODE = re.compile(r"\bpl[a-z0-9]{6}\b", re.IGNORECASE)
_REF = re.compile(r"(?:\bref\w*|\bra9m\b|\bnumero\b|\bn°|مرجع|رقم)\s*[:#]?\s*(\d{5,14})", re.IGNORECASE)


def _p(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Order matters: more specific intents first.
INTENTS: list[tuple[str, re.Pattern[str]]] = [
    ("block_key", _p(r"(?:mfatih|mafteh|keychain|porte.?cle|مفتاح|مفاتيح).*(?:dhay3|d3at|dhaya3|perdu|lost|blocki|bloki|7obs|ضيع|بلوكي|طاح)|(?:dhay3|d3at|perdu|lost|blocki|ضيع).*(?:mfatih|keychain|مفتاح)")),
    ("pay_link_code", _p(r"\bpl[a-z0-9]{6}\b")),
    ("repay", _p(r"(?:raj+3|raje3|rja3|rajja3|nraja3|repay|rembours|رجع).*(?:salaf|sleff|credit|kredi|سلف|قرض)|(?:khall?es|kamel|كمل|خلص).*(?:salaf|sleff|credit|kredi|سلف|قرض)")),
    ("credit", _p(r"salaf|sleff|sall?ef|saleff|nesleff|nsall?ef|nstalef|nets?all?ef|tets?all?ef|ts?all?ef|kredi|credit|سلف|تسلف|نتسلف|قرض")),
    ("bill", _p(r"factur|fatoura|فاتوره|\bsteg\b|\bsonede\b|ستاغ|سونيد")),
    ("recharge", _p(r"recharg|charji|tcharji|ncharji|charjili|شارجي|شحن")),
    ("premium", _p(r"premium|بريميوم|bla i3lan|بلا اعلان|abonnement")),
    ("paylink", _p(r"\blien\b|\blink\b|ليان|rabit|رابط|\btalab\b|اطلب|na9bedh|n9abedh")),
    ("savings_withdraw", _p(r"(?:7all|n7ell|sa7ab|nsa7ab|retir|حل|نحل|ساحب).*(?:hadaf|goal|twfir|توفير|هدف|epargn)|(?:hadaf|goal|هدف).*(?:7all|n7ell|sa7ab)")),
    ("savings_deposit", _p(r"(?:7ot|7ott|n7ot|zid|nzid|put|deposit|حط|نحط|زيد).*(?:hadaf|goal|twfir|tawfir|توفير|هدف|epargn)|(?:hadaf|goal|هدف).*(?:7ot|zid|حط)|waff?erli|(?:waff?er|twaff?er|nwaff?er).*(?:fel|lel|fi|f)\s+(?:el\s+)?(?:hadaf|goal)|وفرلي")),
    ("savings_create", _p(r"waff?er|twaff?er|nwaff?er|tawfir|twfir|توفير|وفر|epargn|hadaf|هدف|saving|n7ot flous")),
    ("score", _p(r"\bscore\b|skor|سكور|نقاط")),
    ("sandbox_off", _p(r"(?:khrouj|khroj|okhrej|ekhrej|sortir|exit|leave|ar?je3|rja3|nrajja3|اخرج|ارجع).*(?:7a9i9i|7a9i9|real|حقيقي|ta3l[ei]m|tajrib|تعليم|تجربه|live)")),
    ("sandbox_on", _p(r"ta3l[ei]m|tajrib|tjarreb|njarreb|tjrib|tdrib|tadrib|practice|sandbox|تعليم|تجربه|تدريب|net3allem|nt3allem|نتعلم|نتدرب|نجرب")),
    ("quiz", _p(r"quiz|kwiz|كويز|arnaque|\bnasb\b|نصب|vrai wala|صحيح ولا")),
    ("summary", _p(r"resume|bilan|summary|ملخص|ech-?chahr|chhar|الشهر|khrajt|dkhalt|mou?ssa?ref|masrouf")),
    ("activity", _p(r"activit|historiq|7arak|حركات|3amaliyet|عمليات|transactions|mouvement|a[5k]er")),
    ("balance", _p(r"\bsolde\b|سولد|balance|(?:chhal|9addech|kaddech|kadech|ch7al|9adech|9eddech|قداش|شحال).*(?:3andi|3andy|flous|mte3i|7sabi|wallet|عندي|فلوس|حسابي)|flousi|فلوسي|(?:flous|فلوس).*(?:3andi|عندي)|3andi.*(?:9addech|9adech|9eddech|kaddech|kadech|chhal|ch7al|قداش|شحال)|(?:3andy|3andi)\s+(?:9addech|kadech)|nchouf.*(?:solde|flous)")),
    ("approve_family", _p(r"fa3el|faa3el|fa3al|wafe9|wafi9|\b9bel\b|accept|approve|فعل|وافق|اقبل")),
    ("family_invite", _p(r"a3ila|famille|family|عايله|invite|ad3i")),
    ("agents", _p(r"wakil|وكيل|\bagent\b|win nal9a|win n7ot|cash ?in|cash ?out|cashin|cashout")),
    ("mute", _p(r"(?:ma|la) (?:tfakarnich|tfakrich|tb3athch)|\bmute\b|silence|اسكت|stop (?:notif|nudge)|بلا تفكير")),
    ("unmute", _p(r"fakkarni|فكرني|unmute")),
    ("transfer", _p(r"b3a?th|b3eth|ba3a?th|ba3eth|sift|sayyeft|siyyef|\bwass?el\b|\bsend\b|envoie|envoyer|transfer|virement|ابعث|بعث|سيفط|حول")),
    ("pay_merchant", _p(r"khall?es|khlas|n?khall?es|\bpay\b|payer|ادفع|ندفع|خلص|نخلص|دفع")),
    ("help", _p(r"3awni|3awen|\baide\b|\bhelp\b|مساعده|ساعدني|chnowa\s+(?:tnajj?em|t3mel|ta3mel)|kifech\s+(?:nekhdem|tekhdem|nesta3mel|nest3mel|nesta3mlek)|شنوه تنجم|شنوه تعمل|كيفاش نخدم")),
    ("thanks", _p(r"ya3tik|3aychek|3ayshek|es-?sa7a|essa7a|bessa7a|merci|barakallah|شكرا|مرسي|يعطيك|thanks|\bthx\b|sa7it|bla jmil")),
    ("how_are_you", _p(r"chn[aei]+\s*a?7wel|a7walek|a7wel(?:ek|ik)|kifech\s+(?:7alek|enti|inti)|\bkifek\b|ca va|ça va|كيفاش حالك|كيفك|شنوة احوالك|شنوه احوالك")),
    ("who_are_you", _p(r"chkoun\s+(?:enti|inti|ent)|enti\s+chkoun|chkoun houwa silbankeji|شكون انت|شكون إنت|شكون انتي")),
    ("insult", _p(r"\b(?:hmar|7mar|7mer|nul|zebi|kelb|stupid|idiot)\b|حمار|غبي|كلب|بهيم")),
    ("greet", _p(r"\b(?:ahla|ahlen|aslema|3aslema|asslema|salem|slm|salam|bonjour|bonsoir|hello|hi|hey|labes|labas|chbik|sba7 el khir|msa el khir)\b|سلام|اهلا|مرحبا|لاباس|عسلامه|صباح|مساء|شبيك")),
]

_NEGATIVE = _p(r"(?<![\w])-\s*\d")  # "ab3ath -5 dinar": a minus sign is never a valid amount
_CONFIRM = _p(r"^(?:confirmi|confirm|iyeh|iyyeh|eyh|ey|ih|yes|ok|oui|behi|bahi|aked|akked|اكد|ايه|إيه|باهي|اي|نعم)$")
_CANCEL = _p(r"^(?:la|le|non|no|annuli|annuler|cancel|lghi|lghih|ilgha|ilghi|elgha|elghi|lgha|stop|لا|الغي|لغي|لغيه)$")
_QUIZ_REAL = _p(r"^(?:vrai|real|s7i7|sa7i7|7a9i9i|صحيح|حقيقي|حقيقه)$")
_QUIZ_SCAM = _p(r"^(?:arnaque|scam|nasb|نصب|ارناك)$")


@dataclass
class Intent:
    name: str
    amount: int | None = None
    memo: str = ""
    main_text: str = ""
    code: str | None = None
    reference: str | None = None
    phone: str | None = None
    slots: dict = field(default_factory=dict)


def parse(text: str) -> Intent:
    raw = (text or "").strip()
    memo = ""
    memo_match = _MEMO.search(raw)
    main_raw = raw
    if memo_match:
        memo = memo_match.group(1).strip()[:140]
        main_raw = raw[: memo_match.start()].strip()
    n = normalize(main_raw)
    if _NEGATIVE.search(n):
        return Intent("bad_amount", main_text=main_raw)
    if _CONFIRM.match(n):
        return Intent("confirm_text", main_text=n)
    if _CANCEL.match(n):
        return Intent("cancel_text", main_text=n)
    if _QUIZ_SCAM.match(n):
        return Intent("quiz_answer", main_text=n, slots={"answer": "scam"})
    if _QUIZ_REAL.match(n):
        return Intent("quiz_answer", main_text=n, slots={"answer": "real"})
    code = _PL_CODE.search(n)
    ref = _REF.search(n)
    amount = first_amount(_PL_CODE.sub(" ", _REF.sub(" ", n)))
    intent = Intent("unknown", amount=amount, memo=memo, main_text=main_raw, code=code.group(0).upper() if code else None,
                    reference=ref.group(1) if ref else None, phone=phone_digits(main_raw))
    short = len(n.split()) <= 3
    for name, pattern in INTENTS:
        if name in {"greet", "thanks"} and not short:
            continue  # "Haj Salem" or "merci" inside a long sentence is not a greeting
        if pattern.search(n):
            intent.name = name
            break
    return intent
