"""Silbankeji's spoken lines. Every entry is (arabizi, arabic script).

Written in everyday Tunisian (the way people actually type to each other), not Modern Standard Arabic
and not Egyptian, Levantine or Gulf. Conventions: 3 = ع, 7 = ح, 9 = ق, kh = خ, gh = غ, ch = ش.
Tunisian markers used on purpose: bech (will/so that), tawa (now), barcha (a lot), mouch (not),
famma (there is), -ch negation (ma 3andekch), mte3 (of), yfout (exceeds), tetsallef (borrow) vs
nsalfouk (we lend you).

A native speaker should still read the file once. tests/test_agent_units.py rejects banned
Modern Standard Arabic and other-dialect words in both scripts.
"""
from __future__ import annotations

import json
from contextvars import ContextVar

from app.config_loader import BRAND_PATH, load_brand

PHRASES: dict[str, tuple[str, str]] = {
    "greet": (
        "Aslema {name}! Ena {bot}. Chnowa t7eb ta3mel tawa?",
        "عسلامة {name}! أنا {bot}. شنوّة تحب تعمل توّا؟",
    ),
    "greet_new": (
        "Aslema bik {name}! Ena {bot}. Nwarrik kifech tab3ath w tkhalles flous bla ma tkhaf. T7eb nebdaw bel tajriba?",
        "عسلامة بيك {name}! أنا {bot}. نوريك كيفاش تبعث وتخلّص فلوس بلا ما تخاف. تحب نبداو بالتجربة؟",
    ),
    "balance": ("Tawa 3andek {amount}.", "توّا عندك {amount}."),
    "balance_sandbox": (
        "Fel tajriba 3andek {amount}. Hedhom flous lel tajriba bark, mouch 7a9i9iyin.",
        "في التجربة عندك {amount}. هاذوما فلوس للتجربة برك، موش حقيقيين.",
    ),
    "balance_till": (
        "Fel caisse mte3ek 3andek {amount} cash.",
        "في الـcaisse متاعك عندك {amount} كاش.",
    ),
    "self_transfer": (
        "Ma tnajjemch tab3ath flous l rou7ek.",
        "ما تنجّمش تبعث فلوس لروحك.",
    ),
    "ask_amount": ("9addech t7eb?", "قدّاش تحب؟"),
    "ask_recipient": ("L chkoun t7eb tab3ath?", "لشكون تحب تبعث؟"),
    "ask_merchant": (
        "Win t7eb tkhalles? El cantine, el 7anout wala Atelier Fatma?",
        "وين تحب تخلّص؟ الكانتين، الحانوت ولا Atelier Fatma؟",
    ),
    "ask_operator": (
        "Anhi operateur? Ooredoo, Orange wala Tunisie Telecom?",
        "أنهي أوبراتور؟ Ooredoo، Orange ولا Tunisie Telecom؟",
    ),
    "how_are_you": (
        "Labes, el 7amdoulah! W enti? Chnowa t7eb ta3mel tawa?",
        "لاباس، الحمدلله! وإنتي؟ شنوّة تحب تعمل توّا؟",
    ),
    "who_are_you": (
        "Ena {bot}, el 7asseb mte3ek fi el wallet. Nab3ath flous, nkhalles factures w nwarrik 9addech 3andek, kol chay b'el Confirmi mte3ek.",
        "أنا {bot}، الحاسب متاعك في الواليت. نبعث فلوس، نخلّص فواتير ونوريك قدّاش عندك، وكل شي بالـ Confirmi متاعك.",
    ),
    "insult": (
        "Behi, ma t7ammelch. Goulli chnowa el mochkla w nel9aw 7all.",
        "باهي، ما تحمّلش. قولّي شنوّة المشكلة ونلقاو حل.",
    ),
    "bad_amount": (
        "El mablagh lazem ykoun akbar men zero. 3awed ektebou, mithel 20 dinar.",
        "المبلغ لازم يكون أكبر من صفر. عاود اكتبه، مثلا 20 دينار.",
    ),
    "ask_biller": (
        "Anhi facture? STEG, SONEDE wala telifoun?",
        "أنهي فاتورة؟ STEG، SONEDE ولا تليفون؟",
    ),
    "unknown_person": (
        "Ma l9ithech {name}. 3awed 3attini el esm wala ra9m el telifoun.",
        "ما لقيتش {name}. عاود عطيني الاسم ولا نمرة التليفون.",
    ),
    "unknown_merchant": (
        "Ma 3raftech el 7anout hedhi. Scanni el QR mte3ha.",
        "ما عرفتش الحانوت هاذي. سكانّي الـQR متاعها.",
    ),
    "propose": (
        "Bahi. Hedhi el wara9a. Chouf el esm w el mablagh, w kan kol chay s7i7 dous 3la Confirmi.",
        "باهي. هاذي الورقة. شوف الاسم والمبلغ، وكان كل شي صحيح دوس على أكّد.",
    ),
    "propose_sandbox": (
        "Bahi, hedhi tajriba: ma tkallef chay 7a9i9i. Dous 3la Confirmi bech tjarreb.",
        "باهي، هاذي تجربة: ما تكلّف شي حقيقي. دوس على أكّد باش تجرّب.",
    ),
    "propose_pin": (
        "Bahi. El 7arif yekteb el PIN mte3ou fel wara9a bech yconfirmi.",
        "باهي. الحريف يكتب الـPIN متاعو في الورقة باش يأكّد.",
    ),
    "done_transfer": (
        "Mrigel! Ba3athet {amount} l {name}. Solde jdid: {balance}.",
        "مريڨل! بعثت {amount} ل{name}. السولد الجديد: {balance}.",
    ),
    "done_merchant": (
        "Mrigel! Khallast {amount} l {name}. Solde jdid: {balance}.",
        "مريڨل! خلّصت {amount} ل{name}. السولد الجديد: {balance}.",
    ),
    "done_bill": (
        "Mrigel! Khallast facture {name}: {amount}. Solde jdid: {balance}.",
        "مريڨل! خلّصت فاتورة {name}: {amount}. السولد الجديد: {balance}.",
    ),
    "done_recharge": (
        "Mrigel! Charjit {amount} 3la {name}. Solde jdid: {balance}.",
        "مريڨل! شارجيت {amount} على {name}. السولد الجديد: {balance}.",
    ),
    "done_savings": (
        "Mrigel! 7attit {amount} fi {name}. 3andek {saved} men {target}.",
        "مريڨل! حطّيت {amount} في {name}. عندك {saved} من {target}.",
    ),
    "done_savings_out": (
        "Mrigel! 7allit {amount} men {name}. Solde jdid: {balance}.",
        "مريڨل! حلّيت {amount} من {name}. السولد الجديد: {balance}.",
    ),
    "done_credit": (
        "Mrigel! Wselek {amount} fel solde. Raja3hom 9bal {date}.",
        "مريڨل! وصلك {amount} في السولد. رجّعهم قبل {date}.",
    ),
    "done_repay": (
        "Mrigel! Raja3t {amount}. Mazel 3andek {left} salaf.",
        "مريڨل! رجّعت {amount}. مازال عندك {left} سلف.",
    ),
    "done_repay_all": (
        "Kammalt el salaf. Bravo 3lik!",
        "كمّلت السلف. برافو عليك!",
    ),
    "done_cash_in": (
        "Mrigel! Wsal {amount} lel wallet mte3 {name}. Solde jdid: {balance}.",
        "مريڨل! وصل {amount} للوالات متاع {name}. السولد الجديد: {balance}.",
    ),
    "done_cash_out": (
        "Mrigel! A3ti {name} {amount} cash. Solde jdid: {balance}.",
        "مريڨل! أعطي {name} {amount} كاش. السولد الجديد: {balance}.",
    ),
    "done_premium": (
        "Mrigel! Wallit premium: bla pub w score a9wa chwaya.",
        "مريڨل! ولّيت premium: بلا pub وسكور أقوى شوية.",
    ),
    "done_family": (
        "Mrigel! 7sab {name} wala yekhdem. Wselha {welcome} hdiya.",
        "مريڨل! حساب {name} ولّى يخدم. وصلها {welcome} هدية.",
    ),
    "done_family_plain": (
        "Mrigel! {name} wala fel 3ayla mte3ek.",
        "مريڨل! {name} ولّى في العايلة متاعك.",
    ),
    "done_link": (
        "Mrigel! El 7arif khallesk {amount}. Solde jdid: {balance}.",
        "مريڨل! الحريف خلّصك {amount}. السولد الجديد: {balance}.",
    ),
    "done_generic": ("Mrigel! Solde jdid: {balance}.", "مريڨل! السولد الجديد: {balance}."),
    "cancelled": (
        "Bahi, lghitha. Flousek kif ma houma.",
        "باهي، لغيتها. فلوسك كيف ما هوما.",
    ),
    "need_button": (
        "Bech tconfirmi dous 3al zorr Confirmi fel wara9a. Ena ma nnajjemch nconfirmi 3lik.",
        "باش تأكّد دوس على الزر أكّد في الورقة. أنا ما نجّمش نأكّد عليك.",
    ),
    "nothing_pending": (
        "Ma famma chay yestanna el confirmation.",
        "ما فمّا شي يستنّى التأكيد.",
    ),
    "insufficient": (
        "Flousek ma yekfouch: 3andek {balance} w lezmek {need}.",
        "فلوسك ما يكفوش: عندك {balance} ولازمك {need}.",
    ),
    "limit": (
        "El mablagh hedha yfout el 7add: {limit}. 3awed b a9all.",
        "المبلغ هذا يفوت الحدّ: {limit}. عاود بأقلّ.",
    ),
    "not_allowed": (
        "El 3amaliya hedhi ma temchich m3a el 7sab mte3ek.",
        "العملية هاذي ما تمشيش مع الحساب متاعك.",
    ),
    "inactive": (
        "El 7sab hedha mazel mouch mfa3el. El wali lezmou yconfirmi.",
        "الحساب هذا مازال موش مفعّل. الولي لازمو يأكّد.",
    ),
    "score": (
        "El score mte3ek {score} 3la 100. {tip}",
        "السكور متاعك {score} على 100. {tip}",
    ),
    "tip_tx": (
        "Bech yetla3: khalles 7anout, facture wala recharge mel wallet.",
        "باش يطلع: خلّص حانوت، فاتورة ولا شارجي من الوالات.",
    ),
    "tip_weeks": (
        "Bech yetla3: ekhdem bel wallet kol jem3a, mouch marra wa7da.",
        "باش يطلع: اخدم بالوالات كل جمعة، موش مرّة وحدة.",
    ),
    "tip_people": (
        "Bech yetla3: khalles w khoudh flous men nes mkhtalfin.",
        "باش يطلع: خلّص وخوذ فلوس من ناس مختلفين.",
    ),
    "tip_family": (
        "Bech yetla3: zid nes men el 3ayla fel wallet.",
        "باش يطلع: زيد ناس من العايلة في الوالات.",
    ),
    "tip_categories": (
        "Bech yetla3: jarreb 7ajet mkhtalfin: facture, recharge, twfir.",
        "باش يطلع: جرّب حاجات مختلفة: فاتورة، شارجي، توفير.",
    ),
    "tip_full": ("Bravo, el score mte3ek bahi barcha.", "برافو، السكور متاعك باهي برشا."),
    "credit_ok": (
        "Bahi! Tnajem tetsallef 7atta {limit} 3la {days} youm. El score mte3ek {score}.",
        "باهي! تنجم تتسلّف حتى {limit} على {days} يوم. السكور متاعك {score}.",
    ),
    "credit_low": (
        "Mazel chwaya. El score mte3ek {score} w lezmek {need} 3al a9all bech tetsallef.",
        "مازال شوية. السكور متاعك {score} ولازمك {need} على الأقل باش تتسلّف.",
    ),
    "credit_gaming": (
        "Ma nnajmouch nsalfouk tawa. Famma 7arakat flous tdour bin nafs el nes, w ma yzidouch fel score.",
        "ما نجّموش نسلّفوك توّا. فمّا حركات فلوس تدور بين نفس الناس، وما يزيدوش في السكور.",
    ),
    "credit_minor": (
        "Ma nsalfouch el sghar (ta7t el 18 3am).",
        "ما نسلّفوش الصغار (تحت الـ18 عام).",
    ),
    "credit_open": (
        "3andek salaf mazel ma raja3touch. Raja3ou 9bal.",
        "عندك سلف مازال ما رجّعتوش. رجّعو قبل.",
    ),
    "credit_sandbox": (
        "Fel tajriba ma famma salaf 7a9i9i. Okhrej mel tajriba w 3awed.",
        "في التجربة ما فمّا سلف حقيقي. اخرج من التجربة وعاود.",
    ),
    "sandbox_not_here": (
        "Hedhi ma temchich fel tajriba. Okhrej mel tajriba w 3awed.",
        "هاذي ما تمشيش في التجربة. اخرج من التجربة وعاود.",
    ),
    "credit_too_much": (
        "El 7add mte3ek {limit}. Otlob mablagh a9all.",
        "الحدّ متاعك {limit}. اطلب مبلغ أقلّ.",
    ),
    "repay_none": (
        "Ma 3andekch salaf bech traje3ou.",
        "ما عندكش سلف باش ترجّعو.",
    ),
    "summary": (
        "Fel 30 youm lekhrin: dkhal {income} w masrouf {spent}. Akther masrouf fi {top}.",
        "في آخر 30 يوم: دخل {income} ومصروف {spent}. أكثر مصروف في {top}.",
    ),
    "summary_empty": (
        "Mazel ma famma 7arakat fel 30 youm lekhrin.",
        "مازال ما فمّا حركات في آخر 30 يوم.",
    ),
    "activity_empty": ("Mazel ma famma 7arakat.", "مازال ما فمّا حركات."),
    "activity": ("Hedhi akher el 7arakat mte3ek.", "هاذي آخر الحركات متاعك."),
    "sandbox_on": (
        "Bahi! Dkhelna lel tajriba. El flous mouch 7a9i9iyin w ma ta3mel 7atta mochkla. 3andek {amount} lel tajriba.",
        "باهي! دخلنا للتجربة. الفلوس موش حقيقيين وما تعمل حتى مشكلة. عندك {amount} للتجربة.",
    ),
    "sandbox_off": ("Bahi, rja3na lel 7sab el 7a9i9i.", "باهي، رجعنا للحساب الحقيقي."),
    "missions": (
        "Hedhi el missions mte3 tajriba. Kammelhom w ba3d jarreb bel 7a9i9i.",
        "هاذي الـmissions متاع التجربة. كمّلهم وبعد جرّب بالحقيقي.",
    ),
    "mission_done": ("Mrigel! Kammelt mission {name}.", "مريڨل! كمّلت mission {name}."),
    "quiz_intro": (
        "Bahi, nel3bou 'Vrai wala arnaque?'. Hedhi:",
        "باهي، نلعبو 'صحيح ولا نصب؟'. هاذي:",
    ),
    "quiz_right": ("Mrigel! El jaweb s7i7.", "مريڨل! الجواب صحيح."),
    "quiz_wrong": ("Le, mouch hakka. {why}", "لا، موش هكّا. {why}"),
    "quiz_done": (
        "Kammelt el quiz: {right} s7a7 men {total}.",
        "كمّلت الكويز: {right} صحاح من {total}.",
    ),
    "link_created": (
        "3maltlek lien b {amount}. Ab3athou lel 7arif, w ki ykhalles el flous yjiw lel solde.",
        "عملتلك لين بـ{amount}. ابعثو للحريف، وكي يخلّص الفلوس يجيو للسولد.",
    ),
    "link_not_found": ("Ma l9ithech el lien hedha.", "ما لقيتش اللين هذا."),
    "goal_created": (
        "Bahi! Famma hadaf jdid: {name}, {target}. 7ot chwaya chwaya.",
        "باهي! فمّا هدف جديد: {name}، {target}. حطّ شوية شوية.",
    ),
    "goal_missing": (
        "Ma l9ithech el hadaf hedha. Goulli esmou wala 3mel hadaf jdid.",
        "ما لقيتش الهدف هذا. قولّي اسمو ولا اعمل هدف جديد.",
    ),
    "ask_goal": (
        "9addech t7eb twaffer w 3la chnowa?",
        "قدّاش تحب توفّر وعلى شنوّة؟",
    ),
    "agents": (
        "Hedhom el wokala elli 9rab lik:",
        "هاذوما الوكلاء اللي قرب ليك:",
    ),
    "family_invited": (
        "Ba3athet talab lel 3ayla l {name}. Yestanna jawebou.",
        "بعثت طلب للعايلة ل{name}. يستنّى جوابو.",
    ),
    "family_none": (
        "Ma famma chay yestanna men el 3ayla.",
        "ما فمّا شي يستنّى من العايلة.",
    ),
    "key_blocked": (
        "Bloqit el mfta7. Ma 3ad yekhdem. Imchi lel wakil bech yjeddedlek.",
        "بلوكيت المفتاح. ما عاد يخدم. امشي للوكيل باش يجدّدلك.",
    ),
    "nudges_muted": (
        "Bahi, ma nfakrekch mel wa9t lel wa9t. Ama tanbihet el arnaque yebqaw yodhhrou.",
        "باهي، ما نفكّركش من الوقت للوقت. أما تنبيهات النصب يبقاو يظهرو.",
    ),
    "nudges_on": (
        "Bahi, nraja3 nfakrek mel wa9t lel wa9t.",
        "باهي، نرجّع نفكّرك من الوقت للوقت.",
    ),
    "premium_ask": (
        "Premium: bla pub w score a9wa chwaya. Chhar wala 3am?",
        "Premium: بلا pub وسكور أقوى شوية. شهر ولا عام؟",
    ),
    "help": (
        "Nnajem n3awnek tab3ath flous, tkhalles facture wala 7anout, tcharji, twaffer, tchouf el score w tetsallef, w nwarrik 'Vrai wala arnaque'. Goulli chnowa t7eb.",
        "نجّم نعاونك تبعث فلوس، تخلّص فاتورة ولا حانوت، تشارجي، توفّر، تشوف السكور وتتسلّف، ونوريك 'صحيح ولا نصب'. قولّي شنوّة تحب.",
    ),
    "thanks": (
        "Bla jmil! Ena hna dima.",
        "بلا جميل! أنا هنا ديما.",
    ),
    "fallback": (
        "Ma fhemtech mli7. T7eb tab3ath flous, tkhalles facture, wala tchouf el solde?",
        "ما فهمتش مليح. تحب تبعث فلوس، تخلّص فاتورة، ولا تشوف السولد؟",
    ),
    "error_generic": (
        "Sar mochkel sghir. 3awed ba3d chwaya.",
        "صار مشكل صغير. عاود بعد شوية.",
    ),
    "risk_alert": (
        "Estanna! Hedhi tbayen arnaque. El code w el PIN ma ta3tihomch l 7ad, w ma tkhalles chay b 3ajla.",
        "استنّى! هاذي تبان نصب. الكود والـPIN ما تعطيهمش لحدّ، وما تخلّص شي بعجلة.",
    ),
    "risk_proposal": (
        "Bahi, ama estanna: {why}. Kan mt2aked dous 'Mt2aked' w confirmi.",
        "باهي، أما استنّى: {why}. كان متأكّد دوس 'متأكّد' وأكّد.",
    ),
    "why_RISK_NEW_PAYEE": ("ra9m jdid", "نمرة جديدة"),
    "why_RISK_UNUSUAL_AMOUNT": ("mablagh kbir", "مبلغ كبير"),
    "why_RISK_URGENCY": ("fih 3ajla", "فيه عجلة"),
    "why_RISK_SECRET_REQUEST": ("yetlob el code wala el PIN", "يطلب الكود ولا الـPIN"),
    "why_RISK_PRIZE": ("yetkallem 3la ribh w yetlob flous", "يحكي على ربح ويطلب فلوس"),
    "why_RISK_MEMO_INSTRUCTION": ("el note fiha ta3limet", "النوت فيها تعليمات"),
    # behaviour reactions (see behaviour.py)
    "react_hesitation": (
        "Ma3lich, khoudh wa9tek. T7eb nchar7lek el wara9a chwaya chwaya?",
        "ماعليش، خوذ وقتك. تحب نشرحلك الورقة شوية شوية؟",
    ),
    "react_struggle": (
        "Nbassetha 3lik: goulli chnowa t7eb b kelma wa7da, wala ndellek 3la wakil 9rib.",
        "نبسّطها عليك: قولّي شنوّة تحب بكلمة وحدة، ولا ندلّك على وكيل قريب.",
    ),
    "react_idle": (
        "Labes? Mazel ma 3maltch 3amaliya. Jarreb wa7da sghira fel tajriba, ma tkallef chay.",
        "لاباس؟ مازال ما عملتش عملية. جرّب وحدة صغيرة في التجربة، ما تكلّف شي.",
    ),
    "react_cashout": (
        "Chouft tekhrej cash barcha. Jarreb tkhalles 7anout b QR: asra3 w bla ma tjib cash.",
        "شفتك تخرج كاش برشا. جرّب تخلّص حانوت بـQR: أسرع وبلا ما تجيب كاش.",
    ),
    "react_first_tx": (
        "Mrigel! Awel 3amaliya! Mel hna yebda yetbena el score mte3ek.",
        "مريڨل! أوّل عملية! من هنا يبدا يتبنّى السكور متاعك.",
    ),
    "react_first_payment": (
        "Mrigel! Awel khlas jek men 7arif!",
        "مريڨل! أوّل خلاص جاك من حريف!",
    ),
    "react_credit_unlocked": (
        "Mrigel! El score mte3ek wsal {score}: tnajem tetsallef 7atta {limit}.",
        "مريڨل! السكور متاعك وصل {score}: تنجم تتسلّف حتى {limit}.",
    ),
    "react_gaming": (
        "Chouft flous tdour bin nafs el zouz nes. Hedhom ma yetsajlouch fel score. Mouch mochkel, el score yetba3 el 7aja el 7a9i9iya bark.",
        "شفت فلوس تدور بين نفس الزوز ناس. هاذوما ما يتسجّلوش في السكور. موش مشكل، السكور يتبع الحاجة الحقيقية برك.",
    ),
}


def locale_index(locale: str) -> int:
    return 1 if locale == "ar" else 0


def bot_name(locale: str) -> str:
    if locale == "ar":
        with BRAND_PATH.open(encoding="utf-8") as handle:
            return str(json.load(handle).get("nameAr") or load_brand().name)
    return load_brand().name


# While a reply is being built, every line that comes from this file is remembered. The Arabic-script
# version of the same line is what the voice reads aloud (browser Arabic voices cannot read Arabizi).
_SAID: ContextVar[list | None] = ContextVar("silbankeji_said", default=None)


def start_recording() -> None:
    _SAID.set([])


def arabic_parts(text: str) -> list[str]:
    """Arabic-script twins, in reading order, of every remembered line that appears in text."""
    found: list[tuple[int, str]] = []
    seen: set[str] = set()
    for key, rendered, given in _SAID.get() or []:
        position = text.find(rendered)
        if position < 0 or rendered in seen:
            continue
        seen.add(rendered)
        values = dict(given)
        values["bot"] = bot_name("ar")
        found.append((position, PHRASES[key][1].format(**values)))
    return [arabic for _, arabic in sorted(found)]


def say(key: str, locale: str = "arabizi", **values: object) -> str:
    arabizi, arabic = PHRASES[key]
    template = arabic if locale == "ar" else arabizi
    given = dict(values)
    values.setdefault("bot", bot_name(locale))
    rendered = template.format(**values)
    log = _SAID.get()
    if log is not None:
        log.append((key, rendered, given))
    return rendered
