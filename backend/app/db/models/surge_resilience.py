import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class NetworkSurgeAssessment(Base):
    __tablename__ = "network_surge_assessments"
    __table_args__ = (
        UniqueConstraint(
            "created_by",
            "idempotency_key",
            name="uq_network_surge_assessment_request",
        ),
        Index(
            "ix_network_surge_assessments_created_at",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    scope_size: Mapped[int] = mapped_column(Integer, nullable=False)
    data_as_of: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class NetworkSurgeAssessmentHospital(Base):
    __tablename__ = "network_surge_assessment_hospitals"
    __table_args__ = (
        Index(
            "ix_network_surge_assessment_hospitals_hospital_id",
            "hospital_id",
        ),
    )

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("network_surge_assessments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="RESTRICT"),
        primary_key=True,
    )


class NetworkSurgeRecommendation(Base):
    __tablename__ = "network_surge_recommendations"
    __table_args__ = (
        Index(
            "ix_network_surge_recommendations_assessment_id",
            "assessment_id",
        ),
        Index(
            "ix_network_surge_recommendations_status",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("network_surge_assessments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="generated", nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class NetworkSurgeRecommendationHospital(Base):
    __tablename__ = "network_surge_recommendation_hospitals"
    __table_args__ = (
        Index(
            "ix_network_surge_recommendation_hospitals_hospital_id",
            "hospital_id",
        ),
    )

    recommendation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("network_surge_recommendations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(
        String(30), primary_key=True, nullable=False
    )


class NetworkSurgeDecision(Base):
    __tablename__ = "network_surge_decisions"
    __table_args__ = (
        UniqueConstraint(
            "recommendation_id",
            "idempotency_key",
            name="uq_network_surge_decision_request",
        ),
        Index(
            "ix_network_surge_decisions_recommendation_created",
            "recommendation_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recommendation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("network_surge_recommendations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class NetworkSurgeRecoverySnapshot(Base):
    __tablename__ = "network_surge_recovery_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "recommendation_id",
            "idempotency_key",
            name="uq_network_surge_recovery_request",
        ),
        Index(
            "ix_network_surge_recovery_recommendation_created",
            "recommendation_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recommendation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("network_surge_recommendations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    captured_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    recovery_state: Mapped[str] = mapped_column(
        String(30), nullable=False
    )
    metrics: Mapped[dict] = mapped_column(JSON, nullable=False)
    comparison: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
