"""Record native activation attempts separately from successful PBX writes."""
from alembic import op
revision = "0013"
down_revision = "0012"

def upgrade():
    op.execute("""CREATE TABLE rex_native_activations (
        request_id bigint PRIMARY KEY REFERENCES rex_provisioning_executions(request_id) ON DELETE RESTRICT,
        activation_id uuid UNIQUE NOT NULL,
        executed_by text NOT NULL,
        state text NOT NULL CHECK (state IN ('running','runtime_refresh_completed','outcome_unknown')),
        result jsonb,
        started_at timestamptz NOT NULL DEFAULT now(),
        finished_at timestamptz
    )""")

def downgrade():
    raise RuntimeError("Restore a verified pre-activation database backup.")
