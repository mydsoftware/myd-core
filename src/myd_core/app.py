from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from myd_core.api.v1.router import api_router
from myd_core.core.errors import (
    DomainError,
    domain_error_handler,
    http_error_handler,
    validation_error_handler,
)
from myd_core.core.ids import SYSTEM_TENANT_ID
from myd_core.core.settings import get_settings
from myd_core.database import models  # noqa: F401
from myd_core.database.base import Base
from myd_core.database.models import Tenant
from myd_core.database.session import SessionLocal, engine


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="MYD Core API", version="0.1.0", description="MYD Ecosystem Control Plane")
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "If-Match",
            "X-MYD-Bootstrap-Token",
        ],
    )

    @app.on_event("startup")
    def initialize_local_database() -> None:
        if settings.env != "production":
            settings.storage_root.mkdir(parents=True, exist_ok=True)
            Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                if db.get(Tenant, SYSTEM_TENANT_ID) is None:
                    db.add(Tenant(id=SYSTEM_TENANT_ID, name="MYD System", status="active"))
                    db.commit()

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
