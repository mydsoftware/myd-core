import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from myd_core.app import app
from myd_core.core.settings import Settings
from myd_core.database.base import Base
from myd_core.database.session import get_db


@pytest.fixture
def client(monkeypatch, tmp_path):
    settings = Settings(
        env="test",
        database_url="sqlite://",
        storage_root=tmp_path / "objects",
        bootstrap_token="test-bootstrap-secret",
    )
    monkeypatch.setattr("myd_core.core.settings.get_settings", lambda: settings)
    monkeypatch.setattr("myd_core.identity.security.get_settings", lambda: settings)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()
