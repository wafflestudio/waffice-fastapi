from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from app.config.database import Base
from app.models.base import TimestampMixin
from app.models.enums import MemberRole


class ProjectMember(Base, TimestampMixin):
    __tablename__ = "project_members"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    role = Column(Enum(MemberRole), nullable=False)
    position = Column(String(50), nullable=True)

    joined_at = Column(Date, nullable=True)
    left_at = Column(Date, nullable=True)
    # 학기 등록 마감·거부로 종료된 소속이면 그 등록 기간. 마감 후 등록이
    # 확정되면 이 값이 있는 소속만 되살린다. 팀장 보고 등 다른 이유로 끝난
    # 소속은 NULL로 남아 같은 날짜에 끝났어도 되살아나지 않는다.
    closed_by_period_id = Column(
        Integer,
        ForeignKey("semester_registration_periods.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    project = relationship("Project", back_populates="members")
    user = relationship("User", back_populates="project_memberships")
    closed_by_period = relationship("SemesterRegistrationPeriod")

    __table_args__ = (
        Index("idx_members_project", "project_id"),
        Index("idx_members_user", "user_id"),
        Index("idx_members_active", "project_id", "user_id", "left_at"),
        Index("idx_members_closed_by_period", "closed_by_period_id"),
    )
