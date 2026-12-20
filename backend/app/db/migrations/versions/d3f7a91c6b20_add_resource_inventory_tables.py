"""Add resource inventory tables.

Revision ID: d3f7a91c6b20
Revises: 470c9f7addb3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d3f7a91c6b20"
down_revision: Union[str, None] = "470c9f7addb3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # =========================================================
    # MEDICAL EQUIPMENT
    # Matches the existing MedicalEquipment model.
    # =========================================================

    op.create_table(
        "medical_equipment",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "hospital_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "name",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.String(50),
            nullable=False,
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "unit",
            sa.String(30),
            server_default="Units",
            nullable=False,
        ),
        sa.Column(
            "location",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(30),
            server_default="Available",
            nullable=False,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_medical_equipment_hospital_id",
        "medical_equipment",
        ["hospital_id"],
    )

    op.create_index(
        "ix_medical_equipment_name",
        "medical_equipment",
        ["name"],
    )

    op.create_index(
        "ix_medical_equipment_status",
        "medical_equipment",
        ["status"],
    )

    # =========================================================
    # SUPPLIES & INVENTORY
    # =========================================================

    op.create_table(
        "supplies_inventory",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "hospital_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "name",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.String(50),
            nullable=False,
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "unit",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "location",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity >= 0",
            name="ck_supplies_inventory_quantity_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_supplies_inventory_hospital_id",
        "supplies_inventory",
        ["hospital_id"],
    )

    op.create_index(
        "ix_supplies_inventory_hospital_name",
        "supplies_inventory",
        ["hospital_id", "name"],
    )

    # =========================================================
    # PHARMACY STOCK
    # =========================================================

    op.create_table(
        "pharmacy_stock",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "hospital_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "name",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.String(50),
            nullable=False,
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "unit",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "location",
            sa.String(150),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity >= 0",
            name="ck_pharmacy_stock_quantity_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_pharmacy_stock_hospital_id",
        "pharmacy_stock",
        ["hospital_id"],
    )

    op.create_index(
        "ix_pharmacy_stock_hospital_name",
        "pharmacy_stock",
        ["hospital_id", "name"],
    )


def downgrade() -> None:

    op.drop_table("pharmacy_stock")
    op.drop_table("supplies_inventory")
    op.drop_table("medical_equipment")