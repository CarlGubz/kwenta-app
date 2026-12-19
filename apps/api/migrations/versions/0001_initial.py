"""Initial schema.

Creates every table from the current models. Later changes should be generated with
`alembic revision --autogenerate -m "..."` and reviewed by hand.

Revision ID: 0001
Revises:
Create Date: 2026-12-19
"""

from alembic import op

from kuwenta import models  # noqa: F401
from kuwenta.db import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind)
    if bind.dialect.name == "postgresql":
        # Defense in depth: queries are firm-scoped in code; RLS can be layered on with
        # per-request `SET app.firm_id`. Left as a documented next step (see README).
        pass


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
