"""Record reviewed PBX changes without executing unapproved writes."""
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade():
    op.execute("""CREATE TABLE rex_change_requests (
        id bigserial PRIMARY KEY,
        server_id bigint NOT NULL REFERENCES rex_pbx_servers(id) ON DELETE RESTRICT,
        domain_uuid uuid NOT NULL,
        requested_by text NOT NULL,
        action text NOT NULL,
        reason text NOT NULL,
        payload jsonb NOT NULL DEFAULT '{}'::jsonb,
        status text NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','approved','rejected','cancelled')),
        decided_by text,
        decision_note text,
        created_at timestamptz NOT NULL DEFAULT now(),
        decided_at timestamptz
    )""")
    op.execute("""CREATE INDEX rex_change_requests_scope_idx
        ON rex_change_requests(server_id,domain_uuid,status,created_at DESC)""")


def downgrade():
    raise RuntimeError("Restore a verified pre-change-request database backup.")
