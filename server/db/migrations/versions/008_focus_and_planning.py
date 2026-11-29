"""Add shared focus sessions, groups, guard settings and dated planner entries."""

from alembic import op
import sqlalchemy as sa

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None


def upgrade():
    schema = sa.inspect(op.get_bind())
    if not schema.has_table("focus_states"):
        op.create_table(
            "focus_states",
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
            sa.Column("timer", sa.JSON),
            sa.Column("policy_revision", sa.Integer, nullable=False, server_default="0"),
            sa.Column("policy", sa.JSON),
            sa.Column("locked_until", sa.BigInteger, nullable=False, server_default="0"),
            sa.Column("due_at", sa.BigInteger),
            sa.Column("guard_hash", sa.String(64), unique=True),
            sa.Column("alias", sa.String(32)),
            sa.Column("share_rank", sa.Boolean, nullable=False, server_default="0"),
        )
    if "ix_focus_states_due_at" not in {i["name"] for i in schema.get_indexes("focus_states")}:
        op.create_index("ix_focus_states_due_at", "focus_states", ["due_at"])
    if not schema.has_table("focus_rooms"):
        op.create_table(
            "focus_rooms",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(60), nullable=False),
            sa.Column("invite", sa.String(32), unique=True, nullable=False),
            sa.Column("public", sa.Boolean, nullable=False),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        )
    if not schema.has_table("focus_members"):
        op.create_table(
            "focus_members",
            sa.Column(
                "room_id",
                sa.String(36),
                sa.ForeignKey("focus_rooms.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        )
    if not schema.has_table("focus_results"):
        op.create_table(
            "focus_results",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("room_id", sa.String(36), sa.ForeignKey("focus_rooms.id", ondelete="SET NULL")),
            sa.Column("tag", sa.String(80), nullable=False),
            sa.Column("ended", sa.BigInteger, nullable=False),
            sa.Column("seconds", sa.Integer, nullable=False),
        )
        op.create_index("ix_focus_results_user_id", "focus_results", ["user_id"])
        op.create_index("ix_focus_results_room_id", "focus_results", ["room_id"])
    # SQLite supports an inline nullable foreign key on ADD COLUMN.
    columns = {c["name"] for c in schema.get_columns("schedule_blocks")}
    if "assignment_id" not in columns:
        if op.get_bind().dialect.name == "sqlite":
            op.execute(
                "ALTER TABLE schedule_blocks ADD COLUMN assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL"
            )
        else:
            op.add_column(
                "schedule_blocks",
                sa.Column("assignment_id", sa.Integer, sa.ForeignKey("assignments.id", ondelete="SET NULL")),
            )
    if "focus_zone" not in columns:
        op.add_column("schedule_blocks", sa.Column("focus_zone", sa.String(80)))
    if "starts_on" not in columns:
        op.add_column("schedule_blocks", sa.Column("starts_on", sa.Date))
    if "external_key" not in columns:
        op.add_column("schedule_blocks", sa.Column("external_key", sa.String(150)))
    if "uq_schedule_block_external" not in {i["name"] for i in schema.get_indexes("schedule_blocks")}:
        op.create_index(
            "uq_schedule_block_external", "schedule_blocks", ["profile_id", "external_key"], unique=True
        )


def downgrade():
    op.drop_index("uq_schedule_block_external", table_name="schedule_blocks")
    with op.batch_alter_table("schedule_blocks") as batch:
        batch.drop_column("focus_zone")
        batch.drop_column("starts_on")
        batch.drop_column("external_key")
        batch.drop_column("assignment_id")
    for table in ("focus_results", "focus_members", "focus_rooms", "focus_states"):
        op.drop_table(table)
