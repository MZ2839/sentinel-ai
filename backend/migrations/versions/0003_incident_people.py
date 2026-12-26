"""Record who reported each incident and who made each change."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both stay empty for existing rows. Nobody was signed in when they were written.
    op.add_column("incidents", sa.Column("reported_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_incidents_reported_by_users"),
        "incidents",
        "users",
        ["reported_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column("incident_events", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_incident_events_user_id_users"),
        "incident_events",
        "users",
        ["user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "system_has_no_user", "incident_events", "user_id IS NULL OR actor = 'operator'"
    )


def downgrade() -> None:
    op.drop_column("incident_events", "user_id")
    op.drop_column("incidents", "reported_by")
