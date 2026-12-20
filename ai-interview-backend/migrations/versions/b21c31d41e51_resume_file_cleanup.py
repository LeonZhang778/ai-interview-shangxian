"""Persist pending resume file deletions independently of the resume row."""
from alembic import op
import sqlalchemy as sa

revision = "b21c31d41e51"
down_revision = "a10b20c30d40"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "resume_file_cleanup",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_resume_file_cleanup_next_attempt_at", "resume_file_cleanup", ["next_attempt_at"])


def downgrade():
    op.drop_table("resume_file_cleanup")
