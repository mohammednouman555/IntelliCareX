
"""add appointment duration validation

Revision ID: a82d6f9c4e21
Revises: f7c4a2d1906b
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a82d6f9c4e21"
down_revision: Union[str, None] = "f7c4a2d1906b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "appointments",
        sa.Column(
            "duration_minutes",
            sa.Integer(),
            server_default=sa.text("30"),
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_appointments_duration_minutes_valid",
        "appointments",
        """
        duration_minutes >= 5
        AND duration_minutes <= 240
        AND duration_minutes % 5 = 0
        """,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_appointments_duration_minutes_valid",
        "appointments",
        type_="check",
    )

    op.drop_column(
        "appointments",
        "duration_minutes",
    )
