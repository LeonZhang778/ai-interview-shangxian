"""Durable, expiring account deletion confirmations."""
from alembic import op
import sqlalchemy as sa

revision = "a10b20c30d40"
down_revision = "z8f9a0b1c2d3"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "account_deletion_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now() + interval '24 hours'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for column in ("next_attempt_at", "expires_at"):
        op.create_index(f"ix_account_deletion_outbox_{column}", "account_deletion_outbox", [column])


def downgrade():
    op.drop_table("account_deletion_outbox")
