from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("rex_settings", sa.Column("key", sa.String(128), primary_key=True), sa.Column("value", sa.Text(), nullable=False))

def downgrade():
    op.drop_table("rex_settings")
