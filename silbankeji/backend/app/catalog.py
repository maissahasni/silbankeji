"""People, merchants and billers the agent and the app can address by name."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CashAgent, Device, MerchantProfile, User
from app.textutil import contains_name, normalize, phone_digits

PERSON_ALIASES: dict[str, list[str]] = {
    "Yasmine": ["yasmine", "yasmin", "ياسمين"],
    "Hedi": ["hedi", "hedy", "hadi", "هادي"],
    "Fatma": ["fatma", "fatema", "فاطمه"],
    "Haj Salem": ["haj salem", "salem", "الحاج سالم", "سالم"],
    "Houma": ["houma", "حومه"],
    "Sami": ["sami", "سامي"],
    "Amira": ["amira", "اميره"],
    "Nizar": ["nizar", "نزار"],
    "Rim": ["rim", "ريم"],
    "Anis": ["anis", "انيس"],
    "Sonia": ["sonia", "سونيا"],
    "Karim": ["karim", "كريم"],
    "Meriem": ["meriem", "mariem", "مريم"],
    "Wassim": ["wassim", "وسيم"],
}

MERCHANT_ALIASES: dict[str, list[str]] = {
    "Atelier Fatma": ["atelier fatma", "atelier", "اتيليه"],
    "Cantine Ennour": ["cantine", "cantina", "canteen", "cantine ennour", "ennour", "كانتين", "الكانتين"],
    "7anout Si Slim": ["7anout", "hanout", "7anout si slim", "si slim", "epicerie", "حانوت", "الحانوت"],
}


@dataclass(frozen=True)
class Biller:
    code: str
    label: str
    kind: str  # "utility" or "telecom"
    aliases: tuple[str, ...]


BILLERS: tuple[Biller, ...] = (
    Biller("STEG", "STEG", "utility", ("steg", "ستاغ", "ضوء", "kahraba", "courant")),
    Biller("SONEDE", "SONEDE", "utility", ("sonede", "سونيد", "ma", "eau", "الماء")),
    Biller("TT", "Tunisie Telecom", "telecom", ("tt", "tunisie telecom", "تونس تيليكوم")),
    Biller("OOREDOO", "Ooredoo", "telecom", ("ooredoo", "اوريدو")),
    Biller("ORANGE", "Orange", "telecom", ("orange", "اورنج")),
)
_BILLER_BY_CODE = {b.code: b for b in BILLERS}


def biller_by_code(code: str) -> Biller | None:
    return _BILLER_BY_CODE.get((code or "").upper())


def find_biller(text: str, *, kind: str | None = None) -> Biller | None:
    normalized = normalize(text)
    for biller in BILLERS:
        if kind and biller.kind != kind:
            continue
        if any(contains_name(normalized, alias) for alias in biller.aliases if len(alias) > 2 or alias == "tt"):
            return biller
    return None


def simulate_bill_millimes(user_id: str, biller_code: str, reference: str | None = None) -> int:
    """A stable, pretend bill amount between 12 and 95 DT, to a whole 50 millimes."""
    seed = hashlib.sha256(f"{user_id}:{biller_code}:{reference or 'saved'}".encode()).digest()
    dinars = 12 + (seed[0] * 256 + seed[1]) % 84
    millimes = (seed[2] % 20) * 50
    return dinars * 1000 + millimes


def user_label(session: Session, user: User) -> str:
    merchant = session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == user.id))
    return merchant.trade_name if merchant is not None else user.display_name


def merchant_for_user(session: Session, user_id: str) -> MerchantProfile | None:
    return session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == user_id))


def ensure_merchant_codes(session: Session) -> None:
    for merchant in session.scalars(select(MerchantProfile)).all():
        if not merchant.public_code:
            merchant.public_code = "SBM-" + merchant.id.replace("-", "")[:6].upper()
    session.flush()


def merchant_qr_payload(merchant: MerchantProfile) -> str:
    return f"sb://pay/{merchant.public_code}"


def list_merchants(session: Session) -> list[MerchantProfile]:
    return list(session.scalars(select(MerchantProfile).order_by(MerchantProfile.trade_name)).all())


def find_merchant(session: Session, query: str) -> MerchantProfile | None:
    normalized = normalize(query)
    if not normalized:
        return None
    best: tuple[int, MerchantProfile] | None = None
    for merchant in list_merchants(session):
        names = [merchant.trade_name, merchant.public_code or ""]
        names += MERCHANT_ALIASES.get(merchant.trade_name, [])
        for alias in names:
            if alias and contains_name(normalized, alias):
                score = len(normalize(alias))
                if best is None or score > best[0]:
                    best = (score, merchant)
    return best[1] if best else None


def find_people(session: Session, query: str, *, exclude_id: str | None = None) -> list[User]:
    """Users whose name, alias or phone appear in the text. Longest match first."""
    normalized = normalize(query)
    digits = phone_digits(query)
    matches: list[tuple[int, User]] = []
    for user in session.scalars(select(User).where(User.status != "closed")).all():
        if user.id == exclude_id or user.role in {"ops"}:
            continue
        if digits and user.phone.endswith(digits):
            matches.append((100, user))
            continue
        names = [user.display_name] + PERSON_ALIASES.get(user.display_name, [])
        best = 0
        for alias in names:
            if contains_name(normalized, alias):
                best = max(best, len(normalize(alias)))
        if best:
            matches.append((best, user))
    matches.sort(key=lambda item: -item[0])
    return [user for _score, user in matches]


def search_directory(session: Session, query: str, *, exclude_id: str | None = None, limit: int = 5) -> list[User]:
    """Typeahead for the cash-agent portal: partial names and the last digits of a phone."""
    needle = normalize(query)
    digits = phone_digits(query)
    if len(needle) < 2 and not digits:
        return []
    found: list[User] = []
    for user in session.scalars(select(User).where(User.status != "closed").order_by(User.display_name)).all():
        if user.id == exclude_id or user.role in {"ops", "advertiser", "cash_agent"}:
            continue
        names = [normalize(user.display_name)] + [normalize(a) for a in PERSON_ALIASES.get(user.display_name, [])]
        if any(needle in name for name in names) or (digits and len(digits) >= 3 and user.phone.endswith(digits)):
            found.append(user)
    return found[:limit]


def device_by_code(session: Session, code: str) -> Device | None:
    return session.scalar(select(Device).where(Device.public_code == (code or "").upper()))


def list_cash_agents(session: Session) -> list[CashAgent]:
    return list(session.scalars(select(CashAgent).order_by(CashAgent.name)).all())
