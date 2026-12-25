from alembic import op
import sqlalchemy as sa
revision="0003"
down_revision="0002"
branch_labels=None
depends_on=None

def upgrade():
    op.create_table("rex_pbx_servers",
        sa.Column("id",sa.BigInteger(),sa.Identity(),primary_key=True),
        sa.Column("name",sa.String(100),nullable=False),
        sa.Column("host",sa.String(45),nullable=False,unique=True),
        sa.Column("password_cipher",sa.Text(),nullable=False),
        sa.Column("certificate",sa.Text(),nullable=False),
        sa.Column("certificate_expires",sa.DateTime(timezone=True),nullable=False),
        sa.Column("enabled",sa.Boolean(),nullable=False,server_default=sa.true()),
        sa.Column("status",sa.String(20),nullable=False,server_default="untested"),
        sa.Column("tls",sa.String(20)),
        sa.Column("postgresql",sa.Text()),
        sa.Column("last_checked",sa.DateTime(timezone=True)),
        sa.Column("last_success",sa.DateTime(timezone=True)),
        sa.Column("revision",sa.Integer(),nullable=False,server_default="1"))
def downgrade():
    op.drop_table("rex_pbx_servers")
