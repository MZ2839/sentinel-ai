"""Services, incidents and incident timelines."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = (
    "open",
    "investigating",
    "awaiting_approval",
    "remediating",
    "verifying",
    "resolved",
    "escalated",
    "closed",
)
CATEGORIES = ("availability", "performance", "errors", "capacity", "configuration", "other")

# The fictional company, "Kookaburra Parcels".
DEMO_SERVICES = {
    "parcels-web": "Parcels website",
    "parcels-api": "Parcels API",
    "notifier-worker": "Notification worker",
    "parcels-db": "Parcels database",
    "parcels-redis": "Queue and cache",
}


def _one_of(column: str, values: tuple[str, ...]) -> sa.CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return sa.CheckConstraint(f"{column} IN ({allowed})", name=column)


def upgrade() -> None:
    services = op.create_table(
        "services",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_services")),
        sa.UniqueConstraint("slug", name=op.f("uq_services_slug")),
    )
    op.bulk_insert(
        services,
        [{"id": uuid4(), "slug": slug, "name": name} for slug, name in DEMO_SERVICES.items()],
    )

    op.create_table(
        "incidents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("category", sa.String(32), nullable=True),
        sa.Column("service_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incidents")),
        sa.UniqueConstraint("number", name=op.f("uq_incidents_number")),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["services.id"],
            name=op.f("fk_incidents_service_id_services"),
            ondelete="RESTRICT",
        ),
        _one_of("severity", ("p1", "p2", "p3", "p4")),
        _one_of("status", STATUSES),
        _one_of("category", CATEGORIES),
    )
    op.create_index(
        op.f("ix_incidents_status_severity_opened_at"),
        "incidents",
        ["status", "severity", "opened_at"],
    )
    op.create_index(op.f("ix_incidents_service_id"), "incidents", ["service_id"])

    op.create_table(
        "incident_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor", sa.String(32), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incident_events")),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_incident_events_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        _one_of("event_type", ("created", "updated", "status_changed")),
        _one_of("actor", ("operator", "system")),
    )
    op.create_index(
        op.f("ix_incident_events_incident_id_id"), "incident_events", ["incident_id", "id"]
    )

    # Timelines are an audit record, so the database itself refuses to alter them.
    op.execute(
        """
        CREATE FUNCTION reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER incident_events_append_only
        BEFORE UPDATE OR DELETE ON incident_events
        FOR EACH ROW EXECUTE FUNCTION reject_modification()
        """
    )


def downgrade() -> None:
    op.drop_table("incident_events")
    op.execute("DROP FUNCTION reject_modification()")
    op.drop_table("incidents")
    op.drop_table("services")
