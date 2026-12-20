"""add replay, workload, event audit, and worker monitoring state

Revision ID: 3a4f8d2c61b7
Revises: 977f471c17de
Create Date: 2026-12-03 00:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3a4f8d2c61b7"
down_revision: Union[str, None] = "977f471c17de"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "simulation_runs",
        sa.Column(
            "settings_snapshot",
            sa.JSON(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "simulation_runs",
        sa.Column("workload_cursor_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "simulation_runs",
        sa.Column(
            "workload_sequence",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "simulation_runs",
        sa.Column(
            "workload_shifts_seeded",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.add_column(
        "simulation_events",
        sa.Column("claimed_by", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "simulation_events",
        sa.Column("claim_token", sa.UUID(), nullable=True),
    )
    op.create_index(
        "ix_simulation_events_claimed_by",
        "simulation_events",
        ["claimed_by"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_simulation_event_claim_token",
        "simulation_events",
        ["claim_token"],
    )

    op.create_table(
        "simulation_workers",
        sa.Column("worker_id", sa.String(length=200), nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("process_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_heartbeat_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "last_successful_event_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("last_successful_event_id", sa.UUID(), nullable=True),
        sa.Column("current_event_id", sa.UUID(), nullable=True),
        sa.Column(
            "current_processing_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["current_event_id"],
            ["simulation_events.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["last_successful_event_id"],
            ["simulation_events.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("worker_id"),
    )
    op.create_index(
        "ix_simulation_workers_last_heartbeat_at",
        "simulation_workers",
        ["last_heartbeat_at"],
        unique=False,
    )

    op.create_table(
        "simulation_event_actions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("hospital_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("previous_attempts", sa.Integer(), nullable=False),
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
            ["event_id"], ["simulation_events.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_simulation_event_actions_event_id",
        "simulation_event_actions",
        ["event_id"],
        unique=False,
    )
    op.create_index(
        "ix_simulation_event_actions_hospital_id",
        "simulation_event_actions",
        ["hospital_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_simulation_event_actions_hospital_id",
        table_name="simulation_event_actions",
    )
    op.drop_index(
        "ix_simulation_event_actions_event_id",
        table_name="simulation_event_actions",
    )
    op.drop_table("simulation_event_actions")
    op.drop_index(
        "ix_simulation_workers_last_heartbeat_at",
        table_name="simulation_workers",
    )
    op.drop_table("simulation_workers")
    op.drop_constraint(
        "uq_simulation_event_claim_token",
        "simulation_events",
        type_="unique",
    )
    op.drop_index(
        "ix_simulation_events_claimed_by",
        table_name="simulation_events",
    )
    op.drop_column("simulation_events", "claim_token")
    op.drop_column("simulation_events", "claimed_by")
    op.drop_column("simulation_runs", "workload_shifts_seeded")
    op.drop_column("simulation_runs", "workload_sequence")
    op.drop_column("simulation_runs", "workload_cursor_at")
    op.drop_column("simulation_runs", "settings_snapshot")
