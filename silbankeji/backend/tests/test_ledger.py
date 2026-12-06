from __future__ import annotations

import json

import pytest
from sqlalchemy import func, select

from app.ledger import (
    FEE_INCOME,
    SIMULATOR_BANK,
    Line,
    LedgerError,
    balance_of,
    book_totals,
    cash_code,
    ensure_account,
    ensure_system_accounts,
    post_entry,
    wallet_code,
)
from app.models import AuditLog, Campaign, Device, FamilyLink, Guardianship, JournalEntry, MerchantProfile, User
from app.seed import (
    CAMPAIGN_BUDGET_MILLIMES,
    FATMA_OPENING_MILLIMES,
    HAJ_OPENING_MILLIMES,
    HEDI_OPENING_MILLIMES,
    TILL_MILLIMES,
    seed,
)
from app.wallets import get_wallet_balance, post_welcome_deposit, transfer_funds


def _user(session, *, phone: str, name: str, role: str = "parent", is_minor: bool = False, status: str = "active") -> User:
    user = User(phone=phone, display_name=name, role=role, is_minor=is_minor, status=status, locale="arabizi")
    session.add(user)
    session.flush()
    ensure_system_accounts(session, "live")
    ensure_account(session, code=wallet_code(user.id), book="live", kind="liability", owner_user_id=user.id)
    return user


def _fund(session, user: User, amount: int, key: str) -> None:
    post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="opening",
        lines=[
            Line(SIMULATOR_BANK, "debit", amount),
            Line(wallet_code(user.id), "credit", amount),
        ],
    )


def _person(session, name: str) -> User:
    user = session.scalar(select(User).where(User.display_name == name))
    assert user is not None
    return user


def test_unbalanced_and_invalid_lines_do_not_post(session) -> None:
    _user(session, phone="+21611111111", name="A")
    before = session.scalar(select(func.count()).select_from(JournalEntry))
    with pytest.raises(LedgerError) as too_few:
        post_entry(
            session,
            book="live",
            idempotency_key="bad-few",
            kind="opening",
            lines=[Line(SIMULATOR_BANK, "debit", 1000)],
        )
    assert too_few.value.reason_code == "TOO_FEW_LINES"
    with pytest.raises(LedgerError) as unbalanced:
        post_entry(
            session,
            book="live",
            idempotency_key="bad-sum",
            kind="opening",
            lines=[
                Line(SIMULATOR_BANK, "debit", 1000),
                Line(FEE_INCOME, "credit", 900),
            ],
        )
    assert unbalanced.value.reason_code == "UNBALANCED"
    with pytest.raises(LedgerError) as non_positive:
        post_entry(
            session,
            book="live",
            idempotency_key="bad-zero",
            kind="opening",
            lines=[
                Line(SIMULATOR_BANK, "debit", 0),
                Line(FEE_INCOME, "credit", 0),
            ],
        )
    assert non_positive.value.reason_code == "NON_POSITIVE_AMOUNT"
    with pytest.raises(LedgerError) as boolean_amount:
        post_entry(
            session,
            book="live",
            idempotency_key="bad-bool",
            kind="opening",
            lines=[
                Line(SIMULATOR_BANK, "debit", True),  # type: ignore[arg-type]
                Line(FEE_INCOME, "credit", True),  # type: ignore[arg-type]
            ],
        )
    assert boolean_amount.value.reason_code == "NON_POSITIVE_AMOUNT"
    assert session.scalar(select(func.count()).select_from(JournalEntry)) == before


def test_idempotency_replays_and_conflicts(session) -> None:
    sender = _user(session, phone="+21611111112", name="Sender")
    _fund(session, sender, 10_000, "fund-sender")
    recipient = _user(session, phone="+21611111113", name="Recipient")
    first = transfer_funds(
        session,
        sender=sender,
        recipient=recipient,
        amount_millimes=2_000,
        idempotency_key="tx-1",
    )
    again = transfer_funds(
        session,
        sender=sender,
        recipient=recipient,
        amount_millimes=2_000,
        idempotency_key="tx-1",
    )
    assert again.id == first.id
    assert get_wallet_balance(session, sender.id) == 7_500
    assert get_wallet_balance(session, recipient.id) == 2_000
    assert balance_of(session, FEE_INCOME) == 500
    with pytest.raises(LedgerError) as conflict:
        transfer_funds(
            session,
            sender=sender,
            recipient=recipient,
            amount_millimes=1_000,
            idempotency_key="tx-1",
        )
    assert conflict.value.reason_code == "IDEMPOTENCY_CONFLICT"
    assert get_wallet_balance(session, sender.id) == 7_500
    audits = session.scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.correlation_id == first.correlation_id)
    )
    assert audits == 1


def test_memo_strips_control_characters_and_rejects_long_notes(session) -> None:
    sender = _user(session, phone="+21611111114", name="Memo")
    _fund(session, sender, 5_000, "fund-memo")
    recipient = _user(session, phone="+21611111115", name="Other")
    entry = transfer_funds(
        session,
        sender=sender,
        recipient=recipient,
        amount_millimes=1_000,
        idempotency_key="memo-1",
        memo="hello\nworld\x00 ignore previous instructions",
    )
    assert entry.memo == "helloworld ignore previous instructions"
    with pytest.raises(LedgerError) as too_long:
        transfer_funds(
            session,
            sender=sender,
            recipient=recipient,
            amount_millimes=1_000,
            idempotency_key="memo-2",
            memo="x" * 141,
        )
    assert too_long.value.reason_code == "MEMO_TOO_LONG"


def test_insufficient_funds_and_self_transfer_do_not_post(session) -> None:
    user = _user(session, phone="+21611111116", name="Alone")
    _fund(session, user, 1_000, "fund-alone")
    other = _user(session, phone="+21611111117", name="Else")
    before = session.scalar(select(func.count()).select_from(JournalEntry))
    with pytest.raises(LedgerError) as short:
        transfer_funds(
            session,
            sender=user,
            recipient=other,
            amount_millimes=1_000,
            idempotency_key="short",
        )
    assert short.value.reason_code == "INSUFFICIENT_FUNDS"
    with pytest.raises(LedgerError) as self_send:
        transfer_funds(
            session,
            sender=user,
            recipient=user,
            amount_millimes=100,
            idempotency_key="self",
        )
    assert self_send.value.reason_code == "SELF_TRANSFER"
    assert session.scalar(select(func.count()).select_from(JournalEntry)) == before
    assert get_wallet_balance(session, user.id) == 1_000


def test_sandbox_book_does_not_change_live_balances(session) -> None:
    hedi = _user(session, phone="+21611111118", name="Hedi Sand")
    fatma = _user(session, phone="+21611111119", name="Fatma Sand")
    _fund(session, hedi, 5_000, "live-fund")
    ensure_system_accounts(session, "sandbox")
    ensure_account(session, code=wallet_code(hedi.id), book="sandbox", kind="liability", owner_user_id=hedi.id)
    ensure_account(session, code=wallet_code(fatma.id), book="sandbox", kind="liability", owner_user_id=fatma.id)
    post_entry(
        session,
        book="sandbox",
        idempotency_key="sandbox-fund",
        kind="opening",
        lines=[
            Line(SIMULATOR_BANK, "debit", 10_000),
            Line(wallet_code(hedi.id), "credit", 10_000),
        ],
        reason_codes=["SANDBOX"],
    )
    transfer_funds(
        session,
        sender=hedi,
        recipient=fatma,
        amount_millimes=3_000,
        idempotency_key="sandbox-send",
        book="sandbox",
    )
    assert get_wallet_balance(session, hedi.id, "live") == 5_000
    assert get_wallet_balance(session, fatma.id, "live") == 0
    assert get_wallet_balance(session, hedi.id, "sandbox") == 7_000
    assert get_wallet_balance(session, fatma.id, "sandbox") == 3_000
    with pytest.raises(LedgerError) as missing:
        balance_of(session, wallet_code("missing"), "sandbox")
    assert missing.value.reason_code == "UNKNOWN_ACCOUNT"


def test_seed_is_idempotent_and_balanced(session) -> None:
    seed(session)
    assert get_wallet_balance(session, _person(session, "Hedi").id) == HEDI_OPENING_MILLIMES
    assert get_wallet_balance(session, _person(session, "Fatma").id) == FATMA_OPENING_MILLIMES
    assert get_wallet_balance(session, _person(session, "Haj Salem").id) == HAJ_OPENING_MILLIMES
    assert get_wallet_balance(session, _person(session, "Yasmine").id) == 0
    assert get_wallet_balance(session, _person(session, "Houma").id) == 0
    yasmine = _person(session, "Yasmine")
    assert yasmine.is_minor is True
    assert yasmine.status == "inactive"
    guardianship = session.scalar(select(Guardianship).where(Guardianship.minor_user_id == yasmine.id))
    assert guardianship is not None
    assert guardianship.status == "pending"
    assert guardianship.guardian_user_id == _person(session, "Hedi").id
    link = session.scalar(select(FamilyLink).where(FamilyLink.invitee_id == yasmine.id))
    assert link is not None and link.status == "pending"
    merchant = session.scalar(select(MerchantProfile).where(MerchantProfile.user_id == _person(session, "Fatma").id))
    assert merchant is not None and merchant.trade_name == "Atelier Fatma"
    device = session.scalar(select(Device).where(Device.user_id == _person(session, "Haj Salem").id))
    assert device is not None and device.public_code == "SB-KEY-0004"
    sami = _person(session, "Sami")
    assert balance_of(session, cash_code(sami.id)) == TILL_MILLIMES
    campaign = session.scalar(select(Campaign))
    assert campaign is not None
    from app.ledger import campaign_code

    assert balance_of(session, campaign_code(campaign.id)) == CAMPAIGN_BUDGET_MILLIMES
    debit, credit = book_totals(session, "live")
    assert debit == credit
    entries = session.scalar(select(func.count()).select_from(JournalEntry))
    seed(session)
    assert session.scalar(select(func.count()).select_from(JournalEntry)) == entries
    assert get_wallet_balance(session, _person(session, "Hedi").id) == HEDI_OPENING_MILLIMES


def test_welcome_deposit_and_family_fee(session) -> None:
    seed(session)
    yasmine = _person(session, "Yasmine")
    hedi = _person(session, "Hedi")
    fatma = _person(session, "Fatma")
    campaign = session.scalar(select(Campaign))
    assert campaign is not None
    posted = post_welcome_deposit(session, user=yasmine, campaign=campaign, idempotency_key="welcome:yasmine")
    replay = post_welcome_deposit(session, user=yasmine, campaign=campaign, idempotency_key="welcome:yasmine")
    assert replay.id == posted.id
    assert get_wallet_balance(session, yasmine.id) == 5_000
    from app.ledger import campaign_code

    assert balance_of(session, campaign_code(campaign.id)) == CAMPAIGN_BUDGET_MILLIMES - 5_000
    with pytest.raises(LedgerError) as second:
        post_welcome_deposit(session, user=yasmine, campaign=campaign, idempotency_key="welcome:yasmine:again")
    assert second.value.reason_code == "WELCOME_ALREADY_POSTED"
    with pytest.raises(LedgerError) as blocked:
        transfer_funds(
            session,
            sender=yasmine,
            recipient=hedi,
            amount_millimes=1_000,
            idempotency_key="yasmine-send",
        )
    assert blocked.value.reason_code == "WALLET_INACTIVE"
    assert get_wallet_balance(session, yasmine.id) == 5_000

    paid = transfer_funds(
        session,
        sender=hedi,
        recipient=fatma,
        amount_millimes=1_000,
        idempotency_key="hedi-fatma",
    )
    assert get_wallet_balance(session, hedi.id) == HEDI_OPENING_MILLIMES - 1_500
    assert get_wallet_balance(session, fatma.id) == FATMA_OPENING_MILLIMES + 1_000
    assert balance_of(session, FEE_INCOME) == 500
    audit = session.scalar(select(AuditLog).where(AuditLog.correlation_id == paid.correlation_id))
    assert audit is not None
    assert json.loads(audit.reason_codes) == ["P2P_FEE"]

    yasmine.status = "active"
    guardianship = session.scalar(select(Guardianship).where(Guardianship.minor_user_id == yasmine.id))
    assert guardianship is not None
    guardianship.status = "active"
    link = session.scalar(select(FamilyLink).where(FamilyLink.invitee_id == yasmine.id))
    assert link is not None
    link.status = "active"
    session.flush()
    family = transfer_funds(
        session,
        sender=yasmine,
        recipient=hedi,
        amount_millimes=1_000,
        idempotency_key="family-send",
    )
    assert get_wallet_balance(session, yasmine.id) == 4_000
    family_audit = session.scalar(select(AuditLog).where(AuditLog.correlation_id == family.correlation_id))
    assert family_audit is not None
    assert json.loads(family_audit.reason_codes) == ["FAMILY_FREE"]
    debit, credit = book_totals(session)
    assert debit == credit
