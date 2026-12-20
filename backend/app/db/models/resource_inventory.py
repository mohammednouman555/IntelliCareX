from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ResourceInventoryFields:
    id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    hospital_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    unit: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Units",
    )

    location: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class SuppliesInventory(ResourceInventoryFields, Base):
    __tablename__ = "supplies_inventory"

    __table_args__ = (
        CheckConstraint(
            "quantity >= 0",
            name="ck_supplies_inventory_quantity_nonnegative",
        ),
        Index(
            "ix_supplies_inventory_hospital_name",
            "hospital_id",
            "name",
        ),
    )


class PharmacyStock(ResourceInventoryFields, Base):
    __tablename__ = "pharmacy_stock"

    __table_args__ = (
        CheckConstraint(
            "quantity >= 0",
            name="ck_pharmacy_stock_quantity_nonnegative",
        ),
        Index(
            "ix_pharmacy_stock_hospital_name",
            "hospital_id",
            "name",
        ),
    )