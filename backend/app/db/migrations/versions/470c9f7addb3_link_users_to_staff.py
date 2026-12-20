
"""link users to staff

Revision ID: 470c9f7addb3
Revises: c19d7e4a62b1
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "470c9f7addb3"
down_revision: Union[str, None] = "c19d7e4a62b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "staff_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_users_staff_id_staff",
        "users",
        "staff",
        ["staff_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_unique_constraint(
        "uq_users_staff_id",
        "users",
        ["staff_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_users_staff_id",
        "users",
        type_="unique",
    )

    op.drop_constraint(
        "fk_users_staff_id_staff",
        "users",
        type_="foreignkey",
    )

    op.drop_column("users", "staff_id")
