"""Admin panel: user bans, last-seen time and the admin audit log

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("ban_reason", sa.String(300), nullable=True))
    op.add_column("users", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "admin_audit_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("admin_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admin_email", sa.String(255), nullable=False),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_email", sa.String(255), nullable=True),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("admin_id", "action", "target_user_id", "created_at"):
        op.create_index(f"ix_admin_audit_log_{col}", "admin_audit_log", [col])
    if op.get_bind().dialect.name == "postgresql":  # Supabase: no direct client access, the API uses its own role
        op.execute('ALTER TABLE "admin_audit_log" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table("admin_audit_log")
    for col in ("last_seen_at", "ban_reason", "banned_at"):
        op.drop_column("users", col)
