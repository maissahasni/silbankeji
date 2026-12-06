from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.db import init_db, make_engine, make_session_factory


@pytest.fixture
def session() -> Session:
    engine = make_engine("sqlite://", shared_memory=True)
    init_db(engine)
    factory = make_session_factory(engine)
    db = factory()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()
