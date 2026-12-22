import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from myd_core.app import app
from myd_core.core.ids import SYSTEM_TENANT_ID
from myd_core.core.settings import Settings
from myd_core.database.base import Base
from myd_core.database.models import Tenant
from myd_core.database.session import get_db


@pytest.fixture
def client(monkeypatch, tmp_path):
    settings = Settings(
        env="test",
        database_url="sqlite://",
        storage_root=tmp_path / "objects",
        bootstrap_token="test-bootstrap-secret",
        system_token="test-system-secret",
    )
    monkeypatch.setattr("myd_core.core.settings.get_settings", lambda: settings)
    monkeypatch.setattr("myd_core.identity.security.get_settings", lambda: settings)

    database_url = os.getenv("MYD_TEST_DATABASE_URL", "sqlite://")
    engine_options = {"poolclass": StaticPool}
    if database_url.startswith("sqlite"):
        engine_options["connect_args"] = {"check_same_thread": False}
    engine = create_engine(database_url, **engine_options)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine)() as seed_db:
        seed_db.add(Tenant(id=SYSTEM_TENANT_ID, name="MYD System", status="active"))
        seed_db.commit()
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
