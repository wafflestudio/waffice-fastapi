"""add semester registration tables

Revision ID: c5e8f1a3b7d2
Revises: b7d4e2a9c1f3
Create Date: 2026-12-27

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e8f1a3b7d2"
down_revision: Union[str, None] = "b7d4e2a9c1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Enum names (not values) to match SQLAlchemy's default Enum storage.
_OLD_ACTIONS = (
    "QUALIFICATION_CHANGED",
    "ROLE_CHANGED",
    "PROJECT_JOINED",
    "PROJECT_LEFT",
    "PROJECT_ROLE_CHANGED",
)
_NEW_ACTIONS = (
    "SEMESTER_REGISTRATION_SUBMITTED",
    "SEMESTER_REGISTRATION_UPDATED",
    "SEMESTER_REGISTRATION_PAYMENT_CONFIRMED",
    "SEMESTER_REGISTRATION_EXEMPTED",
    "SEMESTER_REGISTRATION_REJECTED",
    "SEMESTER_REGISTRATION_RESTORED",
)


def _set_audit_actions(actions: Sequence[str]) -> None:
    values = ", ".join(f"'{action}'" for action in actions)
    op.execute(f"ALTER TABLE audit_logs MODIFY COLUMN action ENUM({values}) NOT NULL")


def upgrade() -> None:
    op.create_table(
        "semester_registration_periods",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("semester", sa.String(length=10), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("fee_amount", sa.Integer(), nullable=False),
        sa.Column("bank_account", sa.String(length=200), nullable=False),
        sa.Column(
            "exempt_designer",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "exempt_seminar_leader",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "collect_signature",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "semester", name="uq_semester_registration_periods_semester"
        ),
    )

    op.create_table(
        "registration_targets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("period_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["period_id"], ["semester_registration_periods.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "period_id", "user_id", name="uq_registration_targets_period_user"
        ),
        sa.Index("idx_registration_targets_user", "user_id"),
    )

    op.create_table(
        "semester_registrations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("period_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING", "CONFIRMED", "REJECTED", name="semesterregistrationstatus"
            ),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.BigInteger(), nullable=False),
        sa.Column("is_late", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("depositor_name", sa.String(length=110), nullable=True),
        sa.Column("payment_checked_at", sa.BigInteger(), nullable=True),
        sa.Column("payment_confirmed_at", sa.BigInteger(), nullable=True),
        sa.Column("payment_confirmed_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "exemption_reason",
            sa.Enum("DESIGNER", "SEMINAR_LEADER", name="feeexemptionreason"),
            nullable=True,
        ),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["period_id"], ["semester_registration_periods.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["payment_confirmed_by_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "period_id", "user_id", name="uq_semester_registrations_period_user"
        ),
        sa.UniqueConstraint(
            "period_id",
            "depositor_name",
            name="uq_semester_registrations_period_depositor",
        ),
        sa.Index("idx_semester_registrations_period_status", "period_id", "status"),
        sa.Index("idx_semester_registrations_user", "user_id"),
        sa.Index("idx_semester_registrations_confirmed_by", "payment_confirmed_by_id"),
    )

    op.create_table(
        "member_signatures",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("object_key", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_member_signatures_user_id"),
    )

    op.add_column(
        "project_members", sa.Column("closed_by_period_id", sa.Integer(), nullable=True)
    )
    op.create_index(
        "idx_members_closed_by_period", "project_members", ["closed_by_period_id"]
    )
    op.create_foreign_key(
        "fk_project_members_closed_by_period",
        "project_members",
        "semester_registration_periods",
        ["closed_by_period_id"],
        ["id"],
        ondelete="SET NULL",
    )

    _set_audit_actions(_OLD_ACTIONS + _NEW_ACTIONS)


def downgrade() -> None:
    # 이전 ENUM으로 표현할 수 없는 학기 등록 로그는 등록 테이블과 함께 지운다.
    # 다른 action으로 바꾸면 자격·프로젝트 이력이 왜곡된다.
    values = ", ".join(f"'{action}'" for action in _NEW_ACTIONS)
    op.execute(f"DELETE FROM audit_logs WHERE action IN ({values})")
    _set_audit_actions(_OLD_ACTIONS)

    op.drop_constraint(
        "fk_project_members_closed_by_period", "project_members", type_="foreignkey"
    )
    op.drop_index("idx_members_closed_by_period", table_name="project_members")
    op.drop_column("project_members", "closed_by_period_id")

    op.drop_table("member_signatures")
    op.drop_table("semester_registrations")
    op.drop_table("registration_targets")
    op.drop_table("semester_registration_periods")
