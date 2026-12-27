"""Investigations and the evidence they collect."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

OLD_EVENTS = "event_type IN ('created', 'updated', 'status_changed')"
NEW_EVENTS = (
    "event_type IN ('created', 'updated', 'status_changed',"
    " 'investigation_started', 'investigation_finished')"
)


def _foreign_key(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, ondelete="RESTRICT")


def upgrade() -> None:
    op.create_table(
        "investigations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("end_reason", sa.String(32), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_investigations")),
        _foreign_key("investigations", "incident_id", "incidents"),
        _foreign_key("investigations", "requested_by", "users"),
        sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name="status"),
        sa.CheckConstraint(
            "end_reason IN ('evidence_source_unavailable', 'interrupted', 'internal_error')",
            name="end_reason",
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (end_reason IS NOT NULL)", name="failure_has_a_reason"
        ),
    )
    # Two people who press the button at the same moment cannot start two.
    op.create_index(
        "uq_investigations_one_active",
        "investigations",
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index(
        op.f("ix_investigations_incident_id_created_at"),
        "investigations",
        ["incident_id", "created_at"],
    )
    op.create_index(
        op.f("ix_investigations_status_created_at"), "investigations", ["status", "created_at"]
    )

    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("unusual", sa.Boolean(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence")),
        sa.UniqueConstraint(
            "investigation_id", "number", name=op.f("uq_evidence_investigation_id")
        ),
        _foreign_key("evidence", "investigation_id", "investigations"),
        _foreign_key("evidence", "chunk_id", "document_chunks"),
        sa.CheckConstraint("kind IN ('metric', 'log', 'runbook')", name="kind"),
    )
    # The function was created with the incident timeline in 0001.
    op.execute(
        """
        CREATE TRIGGER evidence_append_only
        BEFORE UPDATE OR DELETE ON evidence
        FOR EACH ROW EXECUTE FUNCTION reject_modification()
        """
    )

    op.drop_constraint(op.f("ck_incident_events_event_type"), "incident_events", type_="check")
    op.create_check_constraint("event_type", "incident_events", NEW_EVENTS)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_incident_events_event_type"), "incident_events", type_="check")
    # Timelines cannot be edited, so entries about investigations stay. New ones are refused.
    op.create_check_constraint(
        "event_type", "incident_events", OLD_EVENTS, postgresql_not_valid=True
    )
    op.drop_table("evidence")
    op.drop_table("investigations")
