"""Initial MYD Core schema."""
from alembic import op
from sqlalchemy import insert, select

from myd_core.core.ids import SYSTEM_TENANT_ID
from myd_core.database import models  # noqa: F401
from myd_core.database.base import Base
from myd_core.database.models import Tenant

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    exists = bind.scalar(select(Tenant.id).where(Tenant.id == SYSTEM_TENANT_ID))
    if exists is None:
        bind.execute(
            insert(Tenant).values(
                id=SYSTEM_TENANT_ID,
                name="MYD System",
                status="active",
            )
        )


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
