from enum import Enum


class Qualification(str, Enum):
    PENDING = "pending"
    ASSOCIATE = "associate"
    REGULAR = "regular"
    ACTIVE = "active"


class ProjectStatus(str, Enum):
    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    ENDED = "ended"


class MemberRole(str, Enum):
    LEADER = "leader"
    MEMBER = "member"


class AuditAction(str, Enum):
    QUALIFICATION_CHANGED = "qualification_changed"
    ROLE_CHANGED = "role_changed"
    PROJECT_JOINED = "project_joined"
    PROJECT_LEFT = "project_left"
    PROJECT_ROLE_CHANGED = "project_role_changed"


class GraduationStatus(str, Enum):
    UNDERGRADUATE = "학부생"
    GRADUATED = "졸업생"
    LEAVE_OF_ABSENCE = "휴학생"
    GRADUATE_STUDENT = "대학원생"


class MemberTrack(str, Enum):
    """회원의 직군. 디자이너는 학기 등록 시 회비 면제 판정에 쓰인다."""

    PROGRAMMER = "programmer"
    DESIGNER = "designer"


class ActivityStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class NotificationChannel(str, Enum):
    EMAIL = "email"
    SMS = "sms"
    BOTH = "both"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class CertificateKind(str, Enum):
    SELF = "self"
    DRAFT = "draft"


class CertificateStatus(str, Enum):
    ISSUED = "issued"
    ORIGINAL_PENDING = "original_pending"


class CertificateEventAction(str, Enum):
    APPLIED = "applied"
    ISSUED = "issued"
    DRAFT_CREATED = "draft_created"
    ORIGINAL_REGISTERED = "original_registered"


class CertificateActorType(str, Enum):
    APPLICANT = "applicant"
    SYSTEM = "system"
    PRESIDENT = "president"
    ADMIN = "admin"


class CertificateSigner(str, Enum):
    PRESIDENT = "president"
    ADVISOR = "advisor"
