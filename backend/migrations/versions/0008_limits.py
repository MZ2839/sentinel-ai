"""What a model call cost, and investigations that stopped at a limit."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD_REASONS = (
    "end_reason IN ('evidence_source_unavailable', 'model_unavailable', 'answer_refused',"
    " 'interrupted', 'internal_error')"
)
NEW_REASONS = (
    "end_reason IN ('evidence_source_unavailable', 'model_unavailable', 'answer_refused',"
    " 'limit_reached', 'interrupted', 'internal_error')"
)


def upgrade() -> None:
    # Every call so far was to a local model, so zero is right for the old ones.
    op.add_column(
        "model_calls",
        sa.Column("cost_usd", sa.Numeric(10, 6), nullable=False, server_default="0"),
    )
    op.alter_column("model_calls", "cost_usd", server_default=None)
    op.drop_constraint(op.f("ck_investigations_end_reason"), "investigations", type_="check")
    op.create_check_constraint("end_reason", "investigations", NEW_REASONS)


def downgrade() -> None:
    op.drop_constraint(op.f("ck_investigations_end_reason"), "investigations", type_="check")
    # Investigations that stopped at a limit stay as they are. New ones are refused.
    op.create_check_constraint(
        "end_reason", "investigations", OLD_REASONS, postgresql_not_valid=True
    )
    op.drop_column("model_calls", "cost_usd")
