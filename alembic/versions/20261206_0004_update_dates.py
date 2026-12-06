"""Календарные даты обновлений и имя демо-руководителя."""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0004"
down_revision = "20261108_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scheduled_updates", sa.Column("scheduled_date", sa.Date()))
    op.add_column("scheduled_updates", sa.Column("initial_scheduled_date", sa.Date()))
    op.execute(sa.text("""
        UPDATE scheduled_updates AS updates
        SET scheduled_date = slots.slot_date, initial_scheduled_date = slots.slot_date
        FROM update_slots AS slots
        WHERE updates.slot_id = slots.id
    """))
    op.create_index("ix_scheduled_updates_scheduled_date", "scheduled_updates", ["scheduled_date"])
    op.create_index("ix_scheduled_updates_initial_scheduled_date", "scheduled_updates", ["initial_scheduled_date"])
    op.execute(sa.text("""
        UPDATE employees
        SET full_name = 'Софья Лане', updated_at = now()
        WHERE email = 'manager@example.com' AND full_name = 'Алексей Орлов'
    """))


def downgrade() -> None:
    op.drop_index("ix_scheduled_updates_initial_scheduled_date", table_name="scheduled_updates")
    op.drop_index("ix_scheduled_updates_scheduled_date", table_name="scheduled_updates")
    op.drop_column("scheduled_updates", "initial_scheduled_date")
    op.drop_column("scheduled_updates", "scheduled_date")
