"""Archive call links and explicit route evidence for tenant summaries."""
from alembic import op

revision="0007"
down_revision="0006"


def upgrade():
    op.execute("""
    ALTER TABLE rex_call_sources
      ADD COLUMN timezone text NOT NULL DEFAULT 'UTC',
      ADD COLUMN summary_start_at timestamptz NOT NULL DEFAULT now();
    ALTER TABLE rex_call_legs
      ADD COLUMN bridge_uuid uuid,
      ADD COLUMN originating_leg_uuid uuid,
      ADD COLUMN route text NOT NULL DEFAULT 'unknown',
      ADD CONSTRAINT rex_call_route CHECK(route IN ('ivr','staff','unknown'));
    CREATE INDEX rex_call_summary_window ON rex_call_legs(server_id,domain_uuid,started)
      INCLUDE(direction,answered,bridge_uuid,originating_leg_uuid,route);
    """)


def downgrade():
    raise RuntimeError("Restore a verified pre-summary backup to preserve call evidence.")
