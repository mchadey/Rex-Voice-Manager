from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("""CREATE TABLE rex_mfa (
        user_id bigint PRIMARY KEY REFERENCES rex_users(id) ON DELETE CASCADE,
        ciphertext text NOT NULL, last_step bigint NOT NULL,
        recovery_hash text, enrolled_at timestamptz NOT NULL DEFAULT now()
    )""")


def downgrade():
    raise RuntimeError("Restore the matching pre-enrollment backup instead of removing MFA.")
