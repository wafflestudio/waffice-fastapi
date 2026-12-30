"""Member semester registration form and pre-transfer names."""

import sqlalchemy as sa

from alembic import op

revision = "e87c4d21ab93"
down_revision = "c5e8f1a3b7d2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("semester_registration_periods", sa.Column("project_ids", sa.JSON()))
    op.add_column(
        "semester_registrations", sa.Column("wants_kakao_invite", sa.Boolean())
    )
    op.add_column("semester_registrations", sa.Column("projects", sa.JSON()))
    op.add_column("semester_registrations", sa.Column("activation", sa.JSON()))
    op.create_table(
        "depositor_reservations",
        sa.Column(
            "period_id",
            sa.Integer(),
            sa.ForeignKey("semester_registration_periods.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("name", sa.String(110), nullable=False),
        sa.UniqueConstraint("period_id", "name", name="uq_depositor_period_name"),
    )
    op.execute(
        "INSERT INTO depositor_reservations (period_id, user_id, name) SELECT period_id, user_id, depositor_name FROM semester_registrations WHERE depositor_name IS NOT NULL"
    )


def downgrade():
    op.drop_column("semester_registrations", "activation")
    op.drop_table("depositor_reservations")
    op.drop_column("semester_registrations", "projects")
    op.drop_column("semester_registrations", "wants_kakao_invite")
    op.drop_column("semester_registration_periods", "project_ids")
