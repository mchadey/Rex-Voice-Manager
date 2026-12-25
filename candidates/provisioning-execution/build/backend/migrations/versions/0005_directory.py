from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("""CREATE TABLE rex_directory_grants (
        user_id bigint NOT NULL REFERENCES rex_users(id) ON DELETE CASCADE,
        server_id bigint NOT NULL REFERENCES rex_pbx_servers(id) ON DELETE CASCADE,
        domain_uuid uuid NOT NULL,
        PRIMARY KEY (user_id, server_id, domain_uuid)
    )""")


def downgrade():
    op.drop_table("rex_directory_grants")
