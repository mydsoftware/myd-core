from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from myd_core.api.v1.router import api_router
from myd_core.core.errors import DomainError, domain_error_handler
from myd_core.core.settings import get_settings
from myd_core.database.base import Base
from myd_core.database import models  # noqa: F401
from myd_core.database.session import engine


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="MYD Core API", version="0.1.0", description="MYD Ecosystem Control Plane", openapi_version="3.1.0")
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_middleware(CORSMiddleware, allow_origins=[], allow_credentials=False, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match", "X-MYD-Bootstrap-Token"])

    @app.on_event("startup")
    def initialize_local_database() -> None:
        if settings.env != "production":
            settings.storage_root.mkdir(parents=True, exist_ok=True)
            Base.metadata.create_all(bind=engine)

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
