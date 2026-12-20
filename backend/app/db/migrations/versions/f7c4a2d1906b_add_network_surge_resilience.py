"""add human-controlled network surge resilience records

Revision ID: f7c4a2d1906b
Revises: 3a4f8d2c61b7
Create Date: 2026-12-10 00:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f7c4a2d1906b"
down_revision: Union[str, None] = "3a4f8d2c61b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "network_surge_assessments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("scope_size", sa.Integer(), nullable=False),
        sa.Column("data_as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "created_by",
            "idempotency_key",
            name="uq_network_surge_assessment_request",
        ),
    )
    op.create_index(
        "ix_network_surge_assessments_created_at",
        "network_surge_assessments",
        ["created_at"],
    )
    op.create_table(
        "network_surge_assessment_hospitals",
        sa.Column("assessment_id", sa.UUID(), nullable=False),
        sa.Column("hospital_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["network_surge_assessments.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"], ["hospitals.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("assessment_id", "hospital_id"),
    )
    op.create_index(
        "ix_network_surge_assessment_hospitals_hospital_id",
        "network_surge_assessment_hospitals",
        ["hospital_id"],
    )
    op.create_table(
        "network_surge_recommendations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("assessment_id", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="generated",
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "version", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["network_surge_assessments.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_network_surge_recommendations_assessment_id",
        "network_surge_recommendations",
        ["assessment_id"],
    )
    op.create_index(
        "ix_network_surge_recommendations_status",
        "network_surge_recommendations",
        ["status"],
    )
    op.create_table(
        "network_surge_recommendation_hospitals",
        sa.Column("recommendation_id", sa.UUID(), nullable=False),
        sa.Column("hospital_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.ForeignKeyConstraint(
            ["hospital_id"], ["hospitals.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["network_surge_recommendations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "recommendation_id", "hospital_id", "role"
        ),
    )
    op.create_index(
        "ix_network_surge_recommendation_hospitals_hospital_id",
        "network_surge_recommendation_hospitals",
        ["hospital_id"],
    )
    op.create_table(
        "network_surge_decisions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("recommendation_id", sa.UUID(), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["network_surge_recommendations.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "recommendation_id",
            "idempotency_key",
            name="uq_network_surge_decision_request",
        ),
    )
    op.create_index(
        "ix_network_surge_decisions_recommendation_created",
        "network_surge_decisions",
        ["recommendation_id", "created_at"],
    )
    op.create_table(
        "network_surge_recovery_snapshots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("recommendation_id", sa.UUID(), nullable=False),
        sa.Column("captured_by", sa.UUID(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("recovery_state", sa.String(length=30), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("comparison", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["captured_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["network_surge_recommendations.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "recommendation_id",
            "idempotency_key",
            name="uq_network_surge_recovery_request",
        ),
    )
    op.create_index(
        "ix_network_surge_recovery_recommendation_created",
        "network_surge_recovery_snapshots",
        ["recommendation_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_network_surge_recovery_recommendation_created",
        table_name="network_surge_recovery_snapshots",
    )
    op.drop_table("network_surge_recovery_snapshots")
    op.drop_index(
        "ix_network_surge_decisions_recommendation_created",
        table_name="network_surge_decisions",
    )
    op.drop_table("network_surge_decisions")
    op.drop_index(
        "ix_network_surge_recommendation_hospitals_hospital_id",
        table_name="network_surge_recommendation_hospitals",
    )
    op.drop_table("network_surge_recommendation_hospitals")
    op.drop_index(
        "ix_network_surge_recommendations_status",
        table_name="network_surge_recommendations",
    )
    op.drop_index(
        "ix_network_surge_recommendations_assessment_id",
        table_name="network_surge_recommendations",
    )
    op.drop_table("network_surge_recommendations")
    op.drop_index(
        "ix_network_surge_assessment_hospitals_hospital_id",
        table_name="network_surge_assessment_hospitals",
    )
    op.drop_table("network_surge_assessment_hospitals")
    op.drop_index(
        "ix_network_surge_assessments_created_at",
        table_name="network_surge_assessments",
    )
    op.drop_table("network_surge_assessments")
