"""The causes that a model proposed, the evidence they cite, and what each call cost."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

OLD_REASONS = "end_reason IN ('evidence_source_unavailable', 'interrupted', 'internal_error')"
NEW_REASONS = (
    "end_reason IN ('evidence_source_unavailable', 'model_unavailable', 'answer_refused',"
    " 'interrupted', 'internal_error')"
)
APPEND_ONLY = ("hypotheses", "hypothesis_evidence", "model_calls")


def _foreign_key(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, ondelete="RESTRICT")


def upgrade() -> None:
    op.add_column("investigations", sa.Column("outcome", sa.String(32), nullable=True))
    op.create_check_constraint(
        "outcome", "investigations", "outcome IN ('supported', 'unsupported', 'unknown')"
    )
    op.create_check_constraint(
        "outcome_only_when_completed",
        "investigations",
        "outcome IS NULL OR status = 'completed'",
    )
    op.drop_constraint(op.f("ck_investigations_end_reason"), "investigations", type_="check")
    op.create_check_constraint("end_reason", "investigations", NEW_REASONS)

    op.create_table(
        "hypotheses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("cause", sa.String(64), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hypotheses")),
        sa.UniqueConstraint(
            "investigation_id", "rank", name=op.f("uq_hypotheses_investigation_id")
        ),
        _foreign_key("hypotheses", "investigation_id", "investigations"),
    )
    op.create_table(
        "hypothesis_evidence",
        sa.Column("hypothesis_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("stance", sa.String(32), nullable=False),
        sa.PrimaryKeyConstraint(
            "hypothesis_id", "evidence_id", name=op.f("pk_hypothesis_evidence")
        ),
        _foreign_key("hypothesis_evidence", "hypothesis_id", "hypotheses"),
        _foreign_key("hypothesis_evidence", "evidence_id", "evidence"),
        sa.CheckConstraint("stance IN ('supports', 'contradicts')", name="stance"),
    )
    op.create_table(
        "model_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("milliseconds", sa.Integer(), nullable=False),
        sa.Column("refused", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_calls")),
        _foreign_key("model_calls", "investigation_id", "investigations"),
    )
    op.create_index(op.f("ix_model_calls_investigation_id"), "model_calls", ["investigation_id"])
    # The function was created with the incident timeline in 0001.
    for table in APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION reject_modification()"
        )


def downgrade() -> None:
    for table in reversed(APPEND_ONLY):
        op.drop_table(table)
    op.drop_constraint(op.f("ck_investigations_end_reason"), "investigations", type_="check")
    # Failures with the newer reasons stay as they are. New ones are refused.
    op.create_check_constraint(
        "end_reason", "investigations", OLD_REASONS, postgresql_not_valid=True
    )
    op.drop_constraint(
        op.f("ck_investigations_outcome_only_when_completed"), "investigations", type_="check"
    )
    op.drop_constraint(op.f("ck_investigations_outcome"), "investigations", type_="check")
    op.drop_column("investigations", "outcome")
