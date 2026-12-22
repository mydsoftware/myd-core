from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
def create_project(payload: ProjectCreate, db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    project = Project(tenant_id=principal.tenant_id, **payload.model_dump(exclude={"metadata"}), metadata_json=payload.metadata)
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Project slug already exists") from None
    db.refresh(project)
    return {"id": project.id, "slug": project.slug, "name": project.name, "status": project.status}


@router.get("")
def list_projects(db: Session = Depends(get_db), principal: Principal = Depends(authenticate)):
    rows = db.scalars(select(Project).where(Project.tenant_id == principal.tenant_id, Project.deleted.is_(False))).all()
    return [{"id": p.id, "slug": p.slug, "name": p.name, "status": p.status} for p in rows]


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
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    db.commit()
    return {"id": project.id, "slug": project.slug, "name": project.name, "status": project.status}
