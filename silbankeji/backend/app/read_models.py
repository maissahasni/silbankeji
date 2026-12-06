from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ledger import balance_of, campaign_code, cash_code
from app.models import Campaign, CashAgent, Guardianship, User
from app.seed import CAMPAIGN_NAME
from app.wallets import get_wallet_balance


def mask_phone(phone: str) -> str:
    if len(phone) < 8:
        return "****"
    return f"{phone[:4]}****{phone[-4:]}"


def demo_snapshot(session: Session) -> dict:
    users = session.scalars(select(User).order_by(User.phone)).all()
    wallets = []
    for user in users:
        guardian_name = None
        guardian_status = None
        if user.is_minor:
            link = session.scalar(select(Guardianship).where(Guardianship.minor_user_id == user.id))
            if link is not None:
                guardian = session.get(User, link.guardian_user_id)
                guardian_status = link.status
                guardian_name = None if guardian is None else guardian.display_name
        till = None
        if user.role == "cash_agent":
            till = balance_of(session, cash_code(user.id), "live")
        wallets.append(
            {
                "id": user.id,
                "display_name": user.display_name,
                "phone": mask_phone(user.phone),
                "role": user.role,
                "status": user.status,
                "is_minor": user.is_minor,
                "balance_millimes": get_wallet_balance(session, user.id, "live"),
                "region_code": user.region_code,
                "guardian_name": guardian_name,
                "guardian_status": guardian_status,
                "till_millimes": till,
            }
        )
    campaign = session.scalar(select(Campaign).where(Campaign.name == CAMPAIGN_NAME))
    campaign_body = None
    if campaign is not None:
        campaign_body = {
            "name": campaign.name,
            "remaining_millimes": balance_of(session, campaign_code(campaign.id), "live"),
        }
    agents = []
    for agent in session.scalars(select(CashAgent).order_by(CashAgent.name)).all():
        till = None
        if agent.user_id is not None:
            till = balance_of(session, cash_code(agent.user_id), "live")
        agents.append(
            {
                "name": agent.name,
                "region_code": agent.region_code,
                "address_label": agent.address_label,
                "till_millimes": till,
            }
        )
    return {
        "simulated": True,
        "wallets": wallets,
        "campaign": campaign_body,
        "cash_agents": agents,
    }
