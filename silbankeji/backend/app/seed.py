from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ledger import (
    OPENING_EQUITY,
    SIMULATOR_BANK,
    Line,
    campaign_code,
    cash_code,
    ensure_account,
    ensure_system_accounts,
    post_entry,
)
from app.models import Campaign, CashAgent, Device, FamilyLink, Guardianship, MerchantProfile, User
from app.wallets import open_wallet

HEDI_OPENING_MILLIMES = 80_000
FATMA_OPENING_MILLIMES = 120_000
HAJ_OPENING_MILLIMES = 40_000
CAMPAIGN_BUDGET_MILLIMES = 500_000
TILL_MILLIMES = 1_000_000

CAMPAIGN_NAME = "Houma welcome"


def seed(session: Session) -> None:
    try:
        _seed(session)
        session.commit()
    except Exception:
        session.rollback()
        raise


def _seed(session: Session) -> None:
    yasmine = _user(
        session,
        phone="+21620000001",
        display_name="Yasmine",
        role="student",
        is_minor=True,
        region_code="tunis",
        status="inactive",
    )
    hedi = _user(
        session,
        phone="+21620000002",
        display_name="Hedi",
        role="parent",
        region_code="tunis",
    )
    fatma = _user(
        session,
        phone="+21620000003",
        display_name="Fatma",
        role="artisan",
        region_code="sidi_bouzid",
    )
    haj = _user(
        session,
        phone="+21620000004",
        display_name="Haj Salem",
        role="elder",
        region_code="nabeul",
        cin_last4="4821",
    )
    houma = _user(
        session,
        phone="+21620000005",
        display_name="Houma",
        role="advertiser",
        region_code="tunis",
    )
    sami = _user(
        session,
        phone="+21620000006",
        display_name="Sami",
        role="cash_agent",
        region_code="ariana",
    )

    _guardianship(session, minor=yasmine, guardian=hedi)
    _family_link(session, inviter=hedi, invitee=yasmine)
    _merchant(session, user=fatma, trade_name="Atelier Fatma", category="pottery", region_code="sidi_bouzid")
    _device(session, user=haj, public_code="SB-KEY-0004", kind="qr")
    campaign = _campaign(session, name=CAMPAIGN_NAME, advertiser=houma)
    _cash_agent(session, name="Sami", region_code="ariana", address_label="Ariana centre", user=sami)
    _cash_agent(session, name="Leila", region_code="sfax", address_label="Sfax medina", user=None)
    _cash_agent(session, name="Mourad", region_code="kef", address_label="El Kef", user=None)

    ensure_system_accounts(session, "live")
    for person in (yasmine, hedi, fatma, haj, houma, sami):
        open_wallet(session, person, "live")
    ensure_account(
        session,
        code=campaign_code(campaign.id),
        book="live",
        kind="liability",
        campaign_id=campaign.id,
    )
    ensure_account(session, code=cash_code(sami.id), book="live", kind="asset", owner_user_id=sami.id)

    _endow_liability(session, campaign_code(campaign.id), CAMPAIGN_BUDGET_MILLIMES, "seed:campaign:houma-welcome")
    _endow_liability(session, f"wallet:{hedi.id}", HEDI_OPENING_MILLIMES, "seed:wallet:hedi")
    _endow_liability(session, f"wallet:{fatma.id}", FATMA_OPENING_MILLIMES, "seed:wallet:fatma")
    _endow_liability(session, f"wallet:{haj.id}", HAJ_OPENING_MILLIMES, "seed:wallet:haj-salem")
    post_entry(
        session,
        book="live",
        idempotency_key="seed:till:sami",
        kind="opening",
        memo="Simulated agent till",
        lines=[
            Line(cash_code(sami.id), "debit", TILL_MILLIMES),
            Line(OPENING_EQUITY, "credit", TILL_MILLIMES),
        ],
        actor_type="system",
        reason_codes=["SEED_TILL"],
    )


def _endow_liability(session: Session, code: str, amount: int, key: str) -> None:
    post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="opening",
        memo="Simulated opening balance",
        lines=[
            Line(SIMULATOR_BANK, "debit", amount),
            Line(code, "credit", amount),
        ],
        actor_type="system",
        reason_codes=["SEED_OPENING"],
    )


def _user(session: Session, **fields: object) -> User:
    phone = str(fields["phone"])
    existing = session.scalar(select(User).where(User.phone == phone))
    if existing is not None:
        return existing
    user = User(**fields)
    session.add(user)
    session.flush()
    return user


def _guardianship(session: Session, *, minor: User, guardian: User) -> None:
    existing = session.scalar(select(Guardianship).where(Guardianship.minor_user_id == minor.id))
    if existing is None:
        session.add(Guardianship(minor_user_id=minor.id, guardian_user_id=guardian.id, status="pending"))
        session.flush()


def _family_link(session: Session, *, inviter: User, invitee: User) -> None:
    existing = session.scalar(
        select(FamilyLink).where(FamilyLink.inviter_id == inviter.id, FamilyLink.invitee_id == invitee.id)
    )
    if existing is None:
        session.add(FamilyLink(inviter_id=inviter.id, invitee_id=invitee.id, status="pending"))
        session.flush()


def _merchant(session: Session, *, user: User, trade_name: str, category: str, region_code: str) -> None:
    existing = session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == user.id))
    if existing is None:
        session.add(
            MerchantProfile(
                user_id=user.id,
                trade_name=trade_name,
                category=category,
                region_code=region_code,
            )
        )
        session.flush()


def _device(session: Session, *, user: User, public_code: str, kind: str) -> None:
    existing = session.scalar(select(Device).where(Device.public_code == public_code))
    if existing is None:
        session.add(Device(user_id=user.id, public_code=public_code, kind=kind))
        session.flush()


def _campaign(session: Session, *, name: str, advertiser: User) -> Campaign:
    existing = session.scalar(select(Campaign).where(Campaign.name == name))
    if existing is not None:
        return existing
    campaign = Campaign(name=name, advertiser_user_id=advertiser.id, status="active")
    session.add(campaign)
    session.flush()
    return campaign


def _cash_agent(
    session: Session,
    *,
    name: str,
    region_code: str,
    address_label: str,
    user: User | None,
) -> None:
    existing = session.scalar(select(CashAgent).where(CashAgent.name == name))
    if existing is None:
        session.add(
            CashAgent(
                name=name,
                region_code=region_code,
                address_label=address_label,
                user_id=None if user is None else user.id,
            )
        )
        session.flush()
