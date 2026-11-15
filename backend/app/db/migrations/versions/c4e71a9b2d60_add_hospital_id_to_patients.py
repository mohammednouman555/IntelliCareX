"""Add hospital_id to patients."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e71a9b2d60"
down_revision: Union[str, None] = "da86b83d9213"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "patients",
        sa.Column("hospital_id", sa.UUID(), nullable=True),
    )

    op.create_foreign_key(
        "fk_patients_hospital_id_hospitals",
        "patients",
        "hospitals",
        ["hospital_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_index(
        "ix_patients_hospital_id",
        "patients",
        ["hospital_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_patients_hospital_id",
        table_name="patients",
    )

    op.drop_constraint(
        "fk_patients_hospital_id_hospitals",
        "patients",
        type_="foreignkey",
    )

    op.drop_column("patients", "hospital_id")
