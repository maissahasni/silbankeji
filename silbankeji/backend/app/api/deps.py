from __future__ import annotations

from typing import Iterator

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.agent import Agent
from app.models import User


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_agent(request: Request) -> Agent:
    agent = getattr(request.app.state, "agent", None)
    if agent is None:
        agent = Agent(request.app.state.settings)
        request.app.state.agent = agent
    return agent


def current_user(
    request: Request,
    session: Session = Depends(get_db),
    x_persona_id: str | None = Header(default=None),
) -> User:
    """Demo-only sign-in: the persona id header picks the person. Real auth would replace this."""
    if not request.app.state.settings.demo_mode:
        raise HTTPException(status_code=401, detail="Sign-in is required.")
    if not x_persona_id:
        raise HTTPException(status_code=401, detail="Pick a persona first.")
    user = session.get(User, x_persona_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Unknown persona.")
    return user


def require_roles(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="This view is not for your role.")
        return user

    return check
