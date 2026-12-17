from alembic import op
revision="0002"
down_revision="0001"
branch_labels=None
depends_on=None
def upgrade():
    op.execute("""CREATE TABLE rex_users (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL, role text NOT NULL CHECK(role IN ('admin','operator')), active boolean NOT NULL DEFAULT true);
    CREATE TABLE rex_sessions (token_hash text PRIMARY KEY, user_id bigint NOT NULL REFERENCES rex_users(id) ON DELETE CASCADE, created_at timestamptz NOT NULL DEFAULT now(), last_seen timestamptz NOT NULL DEFAULT now());
    CREATE TABLE rex_auth_audit (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, event text NOT NULL, username text, created_at timestamptz NOT NULL DEFAULT now());
    CREATE INDEX rex_auth_audit_time ON rex_auth_audit(created_at);
    """)
def downgrade():
    op.execute("DROP TABLE rex_sessions; DROP TABLE rex_auth_audit; DROP TABLE rex_users")
