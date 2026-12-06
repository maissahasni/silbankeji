from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.config_loader import load_brand
from app.read_models import demo_snapshot
from app.schemas import DemoSnapshot, PublicConfig

router = APIRouter(prefix="/api/v1")


@router.get("/config/public", response_model=PublicConfig)
def public_config() -> PublicConfig:
    brand = load_brand()
    return PublicConfig(
        name=brand.name,
        prototype_label=brand.prototype_label,
        locale_default=brand.locale_default,
    )


@router.get("/demo/wallets", response_model=DemoSnapshot)
def demo_wallets(request: Request) -> DemoSnapshot:
    if not request.app.state.settings.demo_mode:
        raise HTTPException(status_code=404, detail="Not available.")
    session = request.app.state.session_factory()
    try:
        return DemoSnapshot.model_validate(demo_snapshot(session))
    finally:
        session.close()
