from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from myd_core.core.audit import record_audit
from myd_core.core.idempotency import record_response, replay_if_present
from myd_core.database.models import Principal, Project
from myd_core.database.session import get_db
from myd_core.identity.security import authenticate

router = APIRouter()


class ProjectCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$")
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    metadata: dict = Field(default_factory=dict)


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    status: str | None = Field(default=None, pattern="^(active|suspended)$")


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    request_data = payload.model_dump()
    replay = replay_if_present(db, principal.tenant_id, idempotency_key, request_data)
    if replay is not None:
        return replay
    project = Project(
        tenant_id=principal.tenant_id,
        **payload.model_dump(exclude={"metadata"}),
        metadata_json=payload.metadata,
    )
    db.add(project)
    db.flush()
    record_audit(db, principal.tenant_id, principal.id, "project.created", "project", project.id, {"slug": project.slug})
    response = {
        "id": project.id,
        "slug": project.slug,
        "name": project.name,
        "status": project.status,
    }
    record_response(db, principal.tenant_id, idempotency_key, request_data, 201, response)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Project slug or idempotency key already exists") from None
    return response


@router.get("")
def list_projects(
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(authenticate),
):
    statement = select(Project).where(
        Project.tenant_id == principal.tenant_id,
        Project.deleted.is_(False),
    )
    if cursor:
        statement = statement.where(Project.id > cursor)
    rows = db.scalars(statement.order_by(Project.id).limit(limit + 1)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": [
            {"id": project.id, "slug": project.slug, "name": project.name, "status": project.status}
            for project in items
        ],
        "next_cursor": items[-1].id if has_more and items else None,
    }


@router.get("/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    project = db.scalar(select(Project).where(Project.id == project_id, Project.tenant_id == principal.tenant_id, Project.deleted.is_(False)))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"id": project.id, "slug": project.slug, "name": project.name, "description": project.description, "metadata": project.metadata_json, "status": project.status}


@router.patch("/{project_id}")
def patch_project(project_id: str, payload: ProjectPatch, db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    project = db.scalar(select(Project).where(Project.id == project_id, Project.tenant_id == principal.tenant_id, Project.deleted.is_(False)))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(project, key, value)
    record_audit(db, principal.tenant_id, principal.id, "project.updated", "project", project.id, {"changed_fields": sorted(changes)})
    db.commit()
    return {"id": project.id, "slug": project.slug, "name": project.name, "status": project.status}
