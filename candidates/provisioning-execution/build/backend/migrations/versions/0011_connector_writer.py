"""Store the scoped PBX connector writer credentials and tenant scope."""
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade():
    op.execute("""ALTER TABLE rex_pbx_servers
        ADD COLUMN connector_username text NOT NULL DEFAULT 'rvm_connector',
        ADD COLUMN connector_password_cipher text,
        ADD COLUMN connector_enabled boolean NOT NULL DEFAULT false,
        ADD COLUMN connector_status text NOT NULL DEFAULT 'not_configured',
        ADD COLUMN connector_tenants jsonb NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN connector_capabilities jsonb NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN connector_last_checked timestamptz""")


def downgrade():
    raise RuntimeError("Restore a verified pre-connector-writer database backup.")
