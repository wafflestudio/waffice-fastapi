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
    SEMESTER_REGISTRATION_SUBMITTED = "semester_registration_submitted"
    SEMESTER_REGISTRATION_UPDATED = "semester_registration_updated"
    SEMESTER_REGISTRATION_PAYMENT_CONFIRMED = "semester_registration_payment_confirmed"
    SEMESTER_REGISTRATION_EXEMPTED = "semester_registration_exempted"
    SEMESTER_REGISTRATION_REJECTED = "semester_registration_rejected"
    SEMESTER_REGISTRATION_RESTORED = "semester_registration_restored"


class GraduationStatus(str, Enum):
    UNDERGRADUATE = "학부생"
    GRADUATED = "졸업생"
    LEAVE_OF_ABSENCE = "휴학생"
    GRADUATE_STUDENT = "대학원생"


class MemberTrack(str, Enum):
    """회원의 직군. 디자이너는 학기 등록 시 회비 면제 판정에 쓰인다."""

    PROGRAMMER = "programmer"
    DESIGNER = "designer"


class SemesterRegistrationStatus(str, Enum):
    """학기 등록 상태. 미제출은 등록 행이 없는 것으로 표현한다."""

    PENDING = "pending"  # 제출함, 입금 확인 대기
    CONFIRMED = "confirmed"  # 입금 확인 또는 면제로 확정
    REJECTED = "rejected"  # 운영팀원이 거부


class FeeExemptionReason(str, Enum):
    DESIGNER = "designer"
    SEMINAR_LEADER = "seminar_leader"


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
