"""Demo-only history so the dashboards and the score have something real to read.

Everything goes through the same money_ops functions the app uses, then entries are backdated.
Gated by Settings.demo_history, so the plain seed (and its tests) stays small.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import ensure_merchant_codes
from app.ledger import SIMULATOR_BANK, Line, post_entry
from app.models import FamilyLink, JournalEntry, MerchantProfile, User
from app.money_ops import (
    DEMO_PIN,
    do_bill,
    do_cash_in,
    do_cash_out,
    do_merchant_payment,
    do_recharge,
    do_transfer,
    hash_pin,
    issue_welcome,
    utcnow,
)
from app.wallets import open_wallet

CUSTOMERS = [
    ("+21620010001", "Amine", "student", "tunis"),
    ("+21620010002", "Ines", "student", "tunis"),
    ("+21620010003", "Mehdi", "parent", "tunis"),
    ("+21620010004", "Rim", "student", "sfax"),
    ("+21620010005", "Karim", "parent", "sfax"),
    ("+21620010006", "Nour", "student", "sfax"),
    ("+21620010007", "Salma", "customer", "sousse"),
    ("+21620010008", "Wassim", "customer", "sousse"),
]
SHOPS = [
    ("+21620020001", "Cantine Ennour", "merchant", "canteen", "tunis"),
    ("+21620020002", "7anout Si Slim", "merchant", "grocery", "sidi_bouzid"),
]
OPS_PHONE = "+21620030001"
MARKER = "demo-history:v1"


def _get(session: Session, phone: str) -> User | None:
    return session.scalar(select(User).where(User.phone == phone))


def _make_user(session: Session, phone: str, name: str, role: str, region: str, created: datetime) -> User:
    user = _get(session, phone)
    if user is not None:
        return user
    user = User(phone=phone, display_name=name, role=role, region_code=region, created_at=created)
    session.add(user)
    session.flush()
    user.pin_hash = hash_pin(user.id, DEMO_PIN)
    open_wallet(session, user, "live")
    return user


def _fund(session: Session, user: User, amount: int, key: str, when: datetime) -> None:
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="opening",
        memo="Simulated opening balance",
        lines=[Line(SIMULATOR_BANK, "debit", amount), Line(f"wallet:{user.id}", "credit", amount)],
        actor_type="system",
        reason_codes=["SEED_OPENING"],
    )
    entry.created_at = when


def _back(entry: JournalEntry, when: datetime) -> None:
    entry.created_at = when


def _days_ago(now: datetime, days: float, hour: int = 10) -> datetime:
    base = now - timedelta(days=days)
    return base.replace(hour=hour, minute=15, second=0, microsecond=0)


def _date_openings_before_history(session: Session, now: datetime) -> None:
    """Opening balances and welcome deposits were posted when seeding ran, so they carried today's date and
    showed up newer than the sales they paid for. Put them at the start of the story."""
    cutoff = now - timedelta(days=2)
    recent = session.scalars(
        select(JournalEntry).where(
            JournalEntry.kind.in_(("opening", "welcome")),
            JournalEntry.created_at >= cutoff,
            ~JournalEntry.idempotency_key.like(f"{MARKER}%"),
        )
    ).all()
    for entry in recent:
        entry.created_at = _days_ago(now, 45 if entry.kind == "opening" else 44, hour=9)
    session.flush()


def seed_history(session: Session, now: datetime | None = None) -> bool:
    """Idempotent. Returns True when it wrote something."""
    now = now or utcnow()
    if session.scalar(select(JournalEntry.id).where(JournalEntry.idempotency_key == f"{MARKER}:done")) is not None:
        return False
    fatma = _get(session, "+21620000003")
    hedi = _get(session, "+21620000002")
    sami = _get(session, "+21620000006")
    if fatma is None or hedi is None or sami is None:
        return False

    customers = [_make_user(session, p, n, r, reg, _days_ago(now, 60 - i * 5)) for i, (p, n, r, reg) in enumerate(CUSTOMERS)]
    shops = []
    for phone, name, role, category, region in SHOPS:
        shop = _make_user(session, phone, name, role, region, _days_ago(now, 70))
        if session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == shop.id)) is None:
            session.add(MerchantProfile(user_id=shop.id, trade_name=name, category=category, region_code=region))
        shops.append(shop)
    _make_user(session, OPS_PHONE, "Kashy Ops", "ops", "tunis", _days_ago(now, 80))
    session.flush()
    ensure_merchant_codes(session)

    for i, customer in enumerate(customers):
        _fund(session, customer, 150_000, f"{MARKER}:fund:{customer.id}", _days_ago(now, 58 - i * 5))
    for shop in shops:
        _fund(session, shop, 20_000, f"{MARKER}:fund:{shop.id}", _days_ago(now, 69))
    session.flush()

    amine, ines, mehdi, rim, karim, nour, salma, wassim = customers
    ennour, slim = shops
    from app.models import MerchantProfile as MP

    def shop_profile(user: User) -> MP:
        return session.scalar(select(MP).where(MP.user_id == user.id))

    counter = 0

    def key() -> str:
        nonlocal counter
        counter += 1
        return f"{MARKER}:{counter}"

    # ---- Fatma: a thin history that scores just under the credit line ----
    atelier = shop_profile(fatma)
    for days, buyer, amount in [(31, amine, 24_000), (30, ines, 18_000), (22, amine, 30_000), (21, ines, 16_000), (9, amine, 28_000), (8, ines, 22_000)]:
        result = do_merchant_payment(session, key=key(), sender=buyer, merchant=atelier, amount=amount, book="live", correlation_id=key())
        _back(result.entry, _days_ago(now, days))
    bill = do_bill(session, key=key(), user=fatma, biller_label="STEG", amount=42_300, reference="saved", book="live", correlation_id=key())
    _back(bill.entry, _days_ago(now, 16))

    # ---- the rest of the town, so dashboards are not empty ----
    plan = [
        (amine, ennour, [(40, 3_500), (33, 4_000), (26, 3_000), (12, 4_500), (5, 3_500), (2, 4_000)]),
        (ines, ennour, [(38, 3_000), (19, 3_500), (11, 3_000), (4, 4_000)]),
        (rim, ennour, [(36, 5_000), (29, 4_500), (15, 5_000), (6, 4_000), (1, 4_500)]),
        (nour, ennour, [(28, 3_000), (14, 3_500)]),
        (mehdi, slim, [(35, 12_000), (24, 9_000), (10, 14_000), (3, 8_000)]),
        (karim, slim, [(34, 15_000), (20, 11_000), (7, 13_000)]),
        (salma, slim, [(18, 7_000), (13, 9_000)]),
        (wassim, slim, [(25, 6_000)]),
    ]
    for buyer, shop, rows in plan:
        profile = shop_profile(shop)
        for days, amount in rows:
            result = do_merchant_payment(session, key=key(), sender=buyer, merchant=profile, amount=amount, book="live", correlation_id=key())
            _back(result.entry, _days_ago(now, days, hour=12))
    for buyer, label, amount, days in [(mehdi, "STEG", 55_000, 17), (karim, "SONEDE", 31_000, 12), (rim, "STEG", 24_000, 9)]:
        result = do_bill(session, key=key(), user=buyer, biller_label=label, amount=amount, reference="saved", book="live", correlation_id=key())
        _back(result.entry, _days_ago(now, days))
    for buyer, provider, amount, days in [(amine, "Ooredoo", 5_000, 13), (ines, "Orange", 5_000, 8), (nour, "Ooredoo", 3_000, 4)]:
        result = do_recharge(session, key=key(), user=buyer, provider_label=provider, phone="20123456", amount=amount, book="live", correlation_id=key())
        _back(result.entry, _days_ago(now, days))
    result = do_cash_out(session, key=key(), agent=sami, customer=karim, amount=40_000, correlation_id=key())
    _back(result.entry, _days_ago(now, 6))
    result = do_cash_in(session, key=key(), agent=sami, customer=wassim, amount=25_000, correlation_id=key())
    _back(result.entry, _days_ago(now, 15))
    # Hedi sends family money (free) so the family component has a real shape in the demo.
    for buyer in (amine,):
        link = FamilyLink(inviter_id=hedi.id, invitee_id=buyer.id, status="active")
        session.add(link)
    session.flush()

    # welcome deposits funded by the Houma campaign, so the advertiser view has data
    for customer in customers[:6]:
        issue_welcome(session, customer, key())
    marker = post_entry(
        session, book="live", idempotency_key=f"{MARKER}:done", kind="opening", memo="Demo history marker",
        lines=[Line(SIMULATOR_BANK, "debit", 1000), Line(f"wallet:{ennour.id}", "credit", 1000)],
        actor_type="system", reason_codes=["SEED_MARKER"],
    )
    _back(marker, _days_ago(now, 1))
    session.flush()
    _date_openings_before_history(session, now)
    return True


def boost_artisan(session: Session, now: datetime | None = None) -> dict:
    """Demo button: one more week of real use for Fatma (sales, a recharge, family money)."""
    now = now or utcnow()
    fatma = _get(session, "+21620000003")
    if fatma is None:
        return {"ok": False}
    done = session.scalar(select(JournalEntry.id).where(JournalEntry.idempotency_key == "demo-boost:1"))
    if done is not None:
        return {"ok": True, "already": True}
    customers = {u.display_name: u for u in session.scalars(select(User).where(User.phone.in_([c[0] for c in CUSTOMERS]))).all()}
    atelier = session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == fatma.id))
    hedi = _get(session, "+21620000002")
    sales = [("Rim", 2, 26_000), ("Karim", 1, 34_000), ("Mehdi", 1, 21_000)]
    for index, (name, days, amount) in enumerate(sales, start=1):
        buyer = customers.get(name)
        if buyer is None:
            continue
        result = do_merchant_payment(session, key=f"demo-boost:{index}", sender=buyer, merchant=atelier, amount=amount, book="live", correlation_id=f"demo-boost-{index}")
        _back(result.entry, _days_ago(now, days))
    recharge = do_recharge(session, key="demo-boost:r", user=fatma, provider_label="Ooredoo", phone="20000003", amount=5_000, book="live", correlation_id="demo-boost-r")
    _back(recharge.entry, _days_ago(now, 1))
    if hedi is not None:
        link = session.scalar(select(FamilyLink).where(FamilyLink.inviter_id == fatma.id, FamilyLink.invitee_id == hedi.id))
        if link is None:
            session.add(FamilyLink(inviter_id=fatma.id, invitee_id=hedi.id, status="active"))
        else:
            link.status = "active"
        session.flush()
        sent = do_transfer(session, key="demo-boost:f", sender=fatma, recipient=hedi, amount=10_000, memo="", book="live", correlation_id="demo-boost-f")
        _back(sent.entry, _days_ago(now, 1, hour=18))
    session.flush()
    return {"ok": True, "already": False}
