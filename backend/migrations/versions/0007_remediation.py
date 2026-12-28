"""Repairs: what was suggested, who approved it, what was done and what was measured."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

OLD_EVENTS = (
    "event_type IN ('created', 'updated', 'status_changed',"
    " 'investigation_started', 'investigation_finished')"
)
NEW_EVENTS = (
    "event_type IN ('created', 'updated', 'status_changed',"
    " 'investigation_started', 'investigation_finished',"
    " 'repair_suggested', 'repair_approved', 'repair_rejected', 'repair_expired',"
    " 'repair_finished', 'repair_measured')"
)
APPEND_ONLY = ("approvals", "verifications")


def _foreign_key(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, ondelete="RESTRICT")


def upgrade() -> None:
    op.create_table(
        "remediation_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target", sa.String(64), nullable=False),
        sa.Column("parameters", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_remediation_requests")),
        sa.UniqueConstraint(
            "investigation_id", name=op.f("uq_remediation_requests_investigation_id")
        ),
        _foreign_key("remediation_requests", "incident_id", "incidents"),
        _foreign_key("remediation_requests", "investigation_id", "investigations"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'withdrawn')", name="status"
        ),
    )
    op.create_index(
        "uq_remediation_requests_one_pending",
        "remediation_requests",
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        op.f("ix_remediation_requests_incident_id_created_at"),
        "remediation_requests",
        ["incident_id", "created_at"],
    )
    op.create_index(
        op.f("ix_remediation_requests_status_expires_at"),
        "remediation_requests",
        ["status", "expires_at"],
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
        sa.UniqueConstraint("request_id", name=op.f("uq_approvals_request_id")),
        _foreign_key("approvals", "request_id", "remediation_requests"),
        _foreign_key("approvals", "decided_by", "users"),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="decision"),
    )
    op.create_table(
        "remediation_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("changed", sa.Boolean(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_remediation_executions")),
        sa.UniqueConstraint("request_id", name=op.f("uq_remediation_executions_request_id")),
        _foreign_key("remediation_executions", "request_id", "remediation_requests"),
        sa.CheckConstraint(
            "status IN ('queued', 'refused', 'started', 'done', 'failed', 'unknown')",
            name="status",
        ),
        sa.CheckConstraint(
            "(status = 'done') = (changed IS NOT NULL)", name="done_says_what_changed"
        ),
    )
    op.create_index(
        op.f("ix_remediation_executions_status_created_at"),
        "remediation_executions",
        ["status", "created_at"],
    )
    op.create_table(
        "verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("check_key", sa.String(64), nullable=False),
        sa.Column("observed", postgresql.JSONB(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verifications")),
        sa.UniqueConstraint(
            "execution_id", "check_key", name=op.f("uq_verifications_execution_id")
        ),
        _foreign_key("verifications", "execution_id", "remediation_executions"),
    )
    # The function was created with the incident timeline in 0001.
    for table in APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION reject_modification()"
        )

    op.drop_constraint(op.f("ck_incident_events_event_type"), "incident_events", type_="check")
    op.create_check_constraint("event_type", "incident_events", NEW_EVENTS)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_incident_events_event_type"), "incident_events", type_="check")
    # Timelines cannot be edited, so entries about repairs stay. New ones are refused.
    op.create_check_constraint(
        "event_type", "incident_events", OLD_EVENTS, postgresql_not_valid=True
    )
    op.drop_table("verifications")
    op.drop_table("remediation_executions")
    op.drop_table("approvals")
    op.drop_table("remediation_requests")
