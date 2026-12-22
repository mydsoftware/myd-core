from fastapi import APIRouter

from myd_core.api.v1.audit import router as audit_router
from myd_core.api.v1.health import router as health_router
from myd_core.api.v1.identity import router as identity_router
from myd_core.api.v1.projects import router as projects_router
from myd_core.api.v1.configurations import router as configurations_router
from myd_core.api.v1.modules import router as modules_router
from myd_core.api.v1.storage import router as storage_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(audit_router, prefix="/audit", tags=["audit"])
api_router.include_router(identity_router, prefix="/identity", tags=["identity"])
api_router.include_router(projects_router, prefix="/projects", tags=["projects"])
api_router.include_router(configurations_router, prefix="/configurations", tags=["configuration"])
api_router.include_router(modules_router, prefix="/modules", tags=["modules"])
api_router.include_router(storage_router, prefix="/storage", tags=["storage"])
