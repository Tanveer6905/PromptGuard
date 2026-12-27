"""Store immutable suite snapshots, run pairs and graded evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_comparisons"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "suites",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint("version = 1", name="suite_version"),
        sa.CheckConstraint("revision > 0", name="positive_revision"),
    )
    op.create_index("suite_history", "suites", ["created_at", "id"])
    op.create_table(
        "runs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("suite_id", sa.Text(), sa.ForeignKey("suites.id"), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("passed_cases", sa.Integer(), nullable=False),
        sa.Column("total_cases", sa.Integer(), nullable=False),
        sa.UniqueConstraint("suite_id", "role", name="one_run_per_role"),
        sa.CheckConstraint("role IN ('baseline', 'candidate')", name="valid_role"),
        sa.CheckConstraint("total_cases BETWEEN 1 AND 100", name="case_count"),
        sa.CheckConstraint("passed_cases BETWEEN 0 AND total_cases", name="pass_count"),
    )
    evidence = sa.JSON().with_variant(JSONB(), "postgresql")
    op.create_table(
        "case_results",
        sa.Column("run_id", sa.Text(), sa.ForeignKey("runs.id"), primary_key=True),
        sa.Column("case_id", sa.Text(), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("score", evidence, nullable=False),
        sa.Column("attempts", evidence, nullable=False),
        sa.UniqueConstraint("run_id", "position", name="one_case_per_position"),
        sa.CheckConstraint("position >= 0", name="case_position"),
    )


def downgrade() -> None:
    op.drop_table("case_results")
    op.drop_table("runs")
    op.drop_table("suites")
