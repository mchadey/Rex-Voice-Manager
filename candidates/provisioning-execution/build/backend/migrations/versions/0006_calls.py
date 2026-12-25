"""Tenant-level opt-in, checkpoint and minimal call-leg archive."""
from alembic import op
revision="0006"
down_revision="0005"

def upgrade():
    op.execute("""
    CREATE TABLE rex_call_sources(
      server_id bigint REFERENCES rex_pbx_servers(id), domain_uuid uuid,
      revision integer NOT NULL, enabled boolean NOT NULL DEFAULT false,
      start_at timestamptz NOT NULL, window_end timestamptz,
      cursor_at timestamptz, cursor_id uuid, last_success timestamptz,
      PRIMARY KEY(server_id,domain_uuid),
      CHECK ((cursor_at IS NULL)=(cursor_id IS NULL))
    );
    CREATE TABLE rex_call_legs(
      server_id bigint, domain_uuid uuid, leg_id uuid, started timestamptz NOT NULL,
      changed timestamptz NOT NULL, direction text NOT NULL,
      answered boolean NOT NULL, missed boolean, duration integer NOT NULL CHECK(duration>=0),
      PRIMARY KEY(server_id,domain_uuid,leg_id),
      FOREIGN KEY(server_id,domain_uuid) REFERENCES rex_call_sources(server_id,domain_uuid)
    );
    CREATE INDEX rex_call_page ON rex_call_legs(server_id,domain_uuid,started DESC,leg_id DESC);
    """)

def downgrade():
    raise RuntimeError("Restore a verified pre-archive backup to preserve call history.")
