
"""add staff scheduling tables

Revision ID: c19d7e4a62b1
Revises: a82d6f9c4e21
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c19d7e4a62b1"
down_revision: Union[str, None] = "a82d6f9c4e21"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "staff_shifts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "staff_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("staff.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "shift_start",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "shift_end",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="Scheduled",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "shift_end > shift_start",
            name="ck_staff_shifts_valid_time_range",
        ),
        sa.CheckConstraint(
            "status IN ('Scheduled', 'Cancelled', 'Completed')",
            name="ck_staff_shifts_valid_status",
        ),
    )

    op.create_index(
        "ix_staff_shifts_staff_id",
        "staff_shifts",
        ["staff_id"],
    )
    op.create_index(
        "ix_staff_shifts_shift_start",
        "staff_shifts",
        ["shift_start"],
    )

    op.create_table(
        "staff_leaves",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "staff_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("staff.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "start_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "end_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="Pending",
            nullable=False,
        ),
        sa.Column(
            "reason",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "end_at > start_at",
            name="ck_staff_leaves_valid_time_range",
        ),
        sa.CheckConstraint(
            """
            status IN (
                'Pending',
                'Approved',
                'Rejected',
                'Cancelled'
            )
            """,
            name="ck_staff_leaves_valid_status",
        ),
    )

    op.create_index(
        "ix_staff_leaves_staff_id",
        "staff_leaves",
        ["staff_id"],
    )
    op.create_index(
        "ix_staff_leaves_start_at",
        "staff_leaves",
        ["start_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_staff_leaves_start_at",
        table_name="staff_leaves",
    )
    op.drop_index(
        "ix_staff_leaves_staff_id",
        table_name="staff_leaves",
    )
    op.drop_table("staff_leaves")

    op.drop_index(
        "ix_staff_shifts_shift_start",
        table_name="staff_shifts",
    )
    op.drop_index(
        "ix_staff_shifts_staff_id",
        table_name="staff_shifts",
    )
    op.drop_table("staff_shifts")
