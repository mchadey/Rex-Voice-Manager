"""Keep the tenant-scoped FusionPBX recording reference for replay."""
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade():
    op.execute("ALTER TABLE rex_call_legs ADD COLUMN recording_path text")
    # Replay the tenant's bounded source once so pre-0009 archive rows gain
    # their normalized recording references and newly exposed CDR fields.
    op.execute("""UPDATE rex_call_sources
        SET window_end=NULL,cursor_at=NULL,cursor_id=NULL,last_success=NULL""")


def downgrade():
    raise RuntimeError("Restore a verified pre-recording archive backup.")
