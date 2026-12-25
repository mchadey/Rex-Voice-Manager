"""Persist reviewed provisioning claims and outcomes before remote effects."""
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade():
    op.execute("ALTER TABLE rex_change_requests ADD COLUMN server_revision integer")
    op.execute("ALTER TABLE rex_change_requests ALTER COLUMN domain_uuid DROP NOT NULL")
    op.execute("""CREATE TABLE rex_provisioning_executions (
        request_id bigint PRIMARY KEY REFERENCES rex_change_requests(id) ON DELETE RESTRICT,
        executed_by text NOT NULL,
        state text NOT NULL CHECK (state IN ('running','pending_activation','outcome_unknown')),
        result jsonb,
        started_at timestamptz NOT NULL DEFAULT now(),
        finished_at timestamptz
    )""")


def downgrade():
    raise RuntimeError("Restore a verified pre-execution database backup.")
