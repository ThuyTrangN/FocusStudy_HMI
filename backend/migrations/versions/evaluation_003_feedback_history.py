"""Versioned consent and immutable survey revision storage; no legacy backfill."""
from alembic import op
import sqlalchemy as sa
revision = "evaluation_003"
down_revision = "0003_session_docs_admin"
branch_labels = None
depends_on = None


def upgrade():
    # Additive only: never rebuild tables containing generated JSON columns.
    op.add_column("evaluations", sa.Column("consent_version", sa.String(64), nullable=True))
    op.add_column("evaluations", sa.Column("consented_at", sa.String(), nullable=True))
    for table, parent, key in (
        ("session_survey_revisions", "session_surveys", "session_id"),
        ("evaluation_survey_revisions", "evaluation_surveys", "evaluation_id"),
    ):
        op.create_table(table,
            sa.Column(key, sa.String(), sa.ForeignKey(parent+"."+key, ondelete="CASCADE"), primary_key=True),
            sa.Column("revision", sa.Integer(), primary_key=True),
            sa.Column("payload", sa.Text(), nullable=False),
            sa.Column("questionnaire_version", sa.String(64), nullable=False),
            sa.Column("editor_id", sa.String(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
            sa.Column("edited_at", sa.String(), nullable=True),
            sa.Column("captured_at", sa.String(), nullable=False),
            sa.Column("original_submitted_at", sa.String(), nullable=True),
            sa.Column("provenance", sa.String(32), nullable=False),
            sa.CheckConstraint("revision >= 1"),
            sa.CheckConstraint("questionnaire_version = json_extract(payload, '$.questionnaire_version')"),
            sa.CheckConstraint("(provenance = 'observed' AND editor_id IS NOT NULL AND edited_at IS NOT NULL) OR "
                               "(provenance = 'legacy_snapshot' AND editor_id IS NULL AND edited_at IS NULL)"))


def downgrade():
    conn = op.get_bind()
    for table in ("session_survey_revisions", "evaluation_survey_revisions"):
        if conn.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Archive survey revisions before downgrade")
    if conn.exec_driver_sql("SELECT 1 FROM evaluations WHERE consent_version IS NOT NULL LIMIT 1").first():
        raise RuntimeError("Archive versioned consent before downgrade")
    op.drop_table("evaluation_survey_revisions")
    op.drop_table("session_survey_revisions")
    op.drop_column("evaluations", "consented_at")
    op.drop_column("evaluations", "consent_version")
