from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.app_routes import router as app_router
from app.api.routes import router
from app.config_loader import load_brand, validate_all
from app import demo_data, engine as engine_mod
from app.db import Base, init_db, make_engine, make_session_factory
from app.ledger import LedgerError
from app.money_ops import ensure_core, ensure_demo_pins
from app.seed import seed
from app.settings import Settings


def bootstrap(session_factory, settings: Settings) -> None:
    db = session_factory()
    try:
        seed(db)
        ensure_core(db)
        ensure_demo_pins(db)
        if settings.demo_history:
            demo_data.seed_history(db)
        db.commit()
    finally:
        db.close()


def rebuild_database(app: FastAPI) -> None:
    """Demo reset: drop every table and seed again."""
    engine = app.state.engine
    Base.metadata.drop_all(engine)
    init_db(engine)
    bootstrap(app.state.session_factory, app.state.settings)
    agent = getattr(app.state, "agent", None)
    if agent is not None:
        app.state.agent = None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine_mod.load_overrides(settings)
    validate_all()
    brand = load_brand()
    if settings.database_url.startswith("sqlite"):
        _ensure_sqlite_parent(settings.database_url)
    engine = make_engine(settings.database_url)
    init_db(engine)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        bootstrap(session_factory, settings)
        yield
        engine.dispose()

    app = FastAPI(title=brand.name, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    app.include_router(app_router)

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"ok": True, "name": brand.name}

    @app.exception_handler(LedgerError)
    def ledger_error(_request, exc: LedgerError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"reasonCode": exc.reason_code, "message": str(exc)})

    return app


def _ensure_sqlite_parent(url: str) -> None:
    from pathlib import Path

    raw = url.removeprefix("sqlite:///")
    if raw == ":memory:" or raw == "":
        return
    Path(raw).parent.mkdir(parents=True, exist_ok=True)


app = create_app()
