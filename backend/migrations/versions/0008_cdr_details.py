"""Preserve searchable call details and replay enrolled sources."""
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.execute("""ALTER TABLE rex_call_legs
        ADD COLUMN caller_number text, ADD COLUMN destination_number text,
        ADD COLUMN dialed_number text, ADD COLUMN billsec numeric,
        ADD COLUMN ended timestamptz, ADD COLUMN hangup_cause text,
        ADD COLUMN recording_referenced boolean""")
    op.execute("""UPDATE rex_call_sources SET start_at='epoch', summary_start_at='epoch',
        window_end=NULL,cursor_at=NULL,cursor_id=NULL,last_success=NULL""")


def downgrade():
    raise RuntimeError("Restore the verified pre-upgrade archive backup.")
