from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Enum,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import relationship

from app.config.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.models.enums import (
    GraduationStatus,
    MemberTrack,
    NotificationChannel,
    ProjectStatus,
    Qualification,
)


class User(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Auth
    google_id = Column(String(255), unique=True, nullable=True)
    # Nullable so temporary members (imported from a roster, never logged in)
    # can exist without a real OAuth email. UNIQUE still holds because MySQL
    # permits multiple NULLs in a unique index.
    email = Column(String(255), nullable=True, unique=True)

    # Profile (required)
    name = Column(String(100), nullable=False)
    # Nullable so a roster-created temporary member whose generation wasn't
    # provided in the upload doesn't get a fake "26" that looks like real data.
    generation = Column(String(20), nullable=True, default="26")

    # Temporary member: created from an admin roster import with only name and
    # student_id populated. Has no email/OAuth identity until the real person
    # signs up. Distinct from qualification=PENDING (an OAuth signup awaiting
    # admin approval), which keeps the /users/pending flow uncluttered.
    is_temporary = Column(Boolean, nullable=False, default=False)

    # Status
    qualification = Column(
        Enum(Qualification), nullable=False, default=Qualification.PENDING
    )
    requested_qualification = Column(Enum(Qualification), nullable=True)
    privacy_policy_agreed = Column(Boolean, nullable=False, default=False)
    terms_agreed = Column(Boolean, nullable=False, default=False)
    email_notifications_agreed = Column(Boolean, nullable=False, default=False)
    sms_notifications_agreed = Column(Boolean, nullable=False, default=False)
    # Dead flag: set at dev-login and returned in profile responses, but no
    # authorization path reads it. Kept for API compatibility (display only).
    is_leader = Column(Boolean, nullable=False, default=False)
    # is_admin / is_president are derived from membership in the single
    # "운영팀" (admin team) project -- see
    # ProjectService.sync_admin_team_roles, the sole writer of both columns.
    # Active members of that project get is_admin=True; its leader(s) get
    # is_president=True. Multiple concurrent leaders (and thus presidents) are
    # allowed, e.g. during a handover.
    is_admin = Column(Boolean, nullable=False, default=False)
    is_president = Column(Boolean, nullable=False, default=False)
    # Break-glass account: always kept is_admin=True regardless of admin
    # team membership (sync_admin_team_roles excludes is_superadmin users from
    # the "reset to False" pass). Never set via any API.
    is_superadmin = Column(Boolean, nullable=False, default=False)

    @property
    def has_admin_access(self) -> bool:
        """Admin-gated actions should check this, not is_admin directly.

        The president is the top of the org hierarchy and always has admin
        access, whether or not is_admin was also explicitly granted.
        """
        return self.is_admin or self.is_president

    @property
    def current_projects(self):
        return [
            m.project
            for m in self.project_memberships
            if m.left_at is None and m.project.status != ProjectStatus.ENDED
        ]

    # Profile (optional)
    phone = Column(String(20), nullable=True)
    # Student ID and phone are private by default (opt-in). Contact email is
    # public by default (opt-out). When shared, each flag exposes the current
    # value only to signed-in regular and active members and admins. The choice
    # survives edits.
    is_phone_public = Column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    affiliation = Column(String(200), nullable=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(500), nullable=True)

    # External links
    github_username = Column(String(100), nullable=True)
    slack_id = Column(String(100), nullable=True)
    websites = Column(JSON, nullable=True)
    # Nullable for the same reason as `generation` above -- a roster-created
    # temporary member with no graduation status provided stays NULL instead
    # of a fake "학부생".
    graduation_status = Column(
        Enum(GraduationStatus), nullable=True, default=GraduationStatus.UNDERGRADUATE
    )

    # 직군 (프로그래머/디자이너). 가입 시 선택하거나 운영진이 활동회원 명부
    # xlsx로 일괄 입력한다. 기존 회원은 값이 없을 수 있어 nullable이다.
    track = Column(Enum(MemberTrack), nullable=True)

    # Academic / professional info
    student_id = Column(String(50), nullable=True)
    is_student_id_public = Column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    department = Column(String(100), nullable=True)

    # Notification preferences
    contact_email = Column(String(255), nullable=True)
    is_contact_email_public = Column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    notification_channel = Column(
        Enum(NotificationChannel),
        nullable=False,
        default=NotificationChannel.EMAIL,
    )

    # Relationships
    audit_logs = relationship(
        "AuditLog",
        back_populates="user",
        foreign_keys="AuditLog.user_id",
        cascade="all, delete-orphan",
    )
    acted_audit_logs = relationship(
        "AuditLog",
        back_populates="actor",
        foreign_keys="AuditLog.actor_id",
    )
    project_memberships = relationship(
        "ProjectMember", back_populates="user", cascade="all, delete-orphan"
    )
    activities = relationship(
        "UserActivity", back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_users_qualification", "qualification"),
        Index("idx_users_is_leader", "is_leader"),
        Index("idx_users_is_admin", "is_admin"),
        Index("idx_users_is_president", "is_president"),
        Index("idx_users_created_at", "created_at"),
        Index("idx_users_is_temporary", "is_temporary"),
        # Roster import matches existing members by student_id.
        Index("idx_users_student_id", "student_id"),
    )
