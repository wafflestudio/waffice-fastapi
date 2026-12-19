from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.models.enums import (
    GraduationStatus,
    MemberTrack,
    NotificationChannel,
    Qualification,
)
from app.schemas.common import Website

if TYPE_CHECKING:
    from app.models.user import User


class CurrentProject(BaseModel):
    """Brief project info for showing a user's current memberships."""

    id: int = Field(description="Unique project identifier")
    name: str = Field(description="Project name")

    model_config = {"from_attributes": True}


# === Request ===
class SignupRequest(BaseModel):
    """Request body for completing user registration after OAuth."""

    auth_token: str = Field(
        description="Temporary auth token received from OAuth callback",
        examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."],
    )
    name: str = Field(
        description="User's display name",
        min_length=1,
        max_length=100,
        examples=["John Doe"],
    )
    generation: str = Field(
        description="Generation/cohort identifier",
        min_length=1,
        max_length=20,
        examples=["23.5"],
    )
    student_id: str = Field(
        description="Student ID",
        min_length=1,
        max_length=50,
        examples=["2021-14205"],
    )
    email: EmailStr = Field(
        description="Preferred contact email",
        examples=["user@example.com"],
    )
    graduation_status: GraduationStatus = Field(
        description="학부생, 졸업생, 휴학생, 대학원생",
    )
    track: MemberTrack | None = Field(
        default=None,
        description="직군: programmer(프로그래머) 또는 designer(디자이너)",
    )
    qualification: Qualification = Field(
        description="Requested membership qualification; account remains pending until approval",
    )
    privacy_policy_agreed: Literal[True] = Field(
        description="Required consent to personal information collection and use",
    )
    terms_agreed: Literal[True] = Field(
        description="Required consent to Waffle Studio articles and regulations",
    )
    email_notifications_agreed: bool = Field(
        default=False,
        description="Optional consent to receive information by email",
    )
    sms_notifications_agreed: bool = Field(
        default=False,
        description="Optional consent to receive information by SMS",
    )
    phone: str | None = Field(
        default=None,
        description="Contact phone number",
        examples=["010-1234-5678"],
    )
    affiliation: str | None = Field(
        default=None,
        description="Current organization or company",
        examples=["Waffle Studio", "Seoul National University"],
    )
    bio: str | None = Field(
        default=None,
        description="Short self-introduction",
        max_length=500,
        examples=["Backend developer interested in distributed systems"],
    )
    github_username: str | None = Field(
        default=None,
        description="GitHub username (without @)",
        examples=["octocat"],
    )


class _ProfileUpdateFields(BaseModel):
    """Profile fields editable by members and admins."""

    name: str | None = Field(
        default=None,
        description="User's display name",
        min_length=1,
        max_length=100,
    )
    phone: str | None = Field(
        default=None,
        description="Contact phone number",
        examples=["010-1234-5678"],
    )
    affiliation: str | None = Field(
        default=None,
        description="Current organization or company",
        examples=["Waffle Studio"],
    )
    bio: str | None = Field(
        default=None,
        description="Short self-introduction",
        max_length=500,
    )
    avatar_url: str | None = Field(
        default=None,
        description="URL to profile image",
        examples=["https://example.com/avatar.jpg"],
    )
    github_username: str | None = Field(
        default=None,
        description="GitHub username (without @)",
        examples=["octocat"],
    )
    slack_id: str | None = Field(
        default=None,
        description="Slack member ID for mentions",
        examples=["U01ABC123DE"],
    )
    websites: list[Website] | None = Field(
        default=None,
        description="List of external websites or social links",
    )
    graduation_status: GraduationStatus | None = Field(
        default=None,
        description="학부생, 졸업생, 휴학생, 대학원생",
    )
    student_id: str | None = Field(
        default=None,
        description="Student ID (e.g., 2021-14205)",
        max_length=50,
    )
    department: str | None = Field(
        default=None,
        description="Department or major",
        max_length=100,
    )
    contact_email: str | None = Field(
        default=None,
        description="Preferred contact email for notifications (defaults to login email)",
        max_length=255,
    )
    notification_channel: NotificationChannel | None = Field(
        default=None,
        description="Preferred notification channel: email, sms, or both",
    )


def _omit_schema_default(schema: dict[str, object]) -> None:
    schema.pop("default", None)


class ProfileUpdateRequest(_ProfileUpdateFields):
    """Request body for updating own profile. All fields are optional."""

    is_student_id_public: bool | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "Share your current student ID with signed-in regular and active members "
            "and admins only. Opt-in follows the field, so admin edits are visible "
            "immediately while enabled. "
            "Omit to keep the current setting."
        ),
        json_schema_extra=_omit_schema_default,
    )
    is_phone_public: bool | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "Share your current phone number with signed-in regular and active members "
            "and admins only. Opt-in follows the field, so admin edits are visible "
            "immediately while enabled. "
            "Omit to keep the current setting."
        ),
        json_schema_extra=_omit_schema_default,
    )
    is_contact_email_public: bool | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "Contact email is public by default to signed-in regular and active "
            "members and admins. Set to false to opt out. Admin edits to the contact "
            "email are visible immediately while sharing is enabled. Omit to keep "
            "the current setting."
        ),
        json_schema_extra=_omit_schema_default,
    )

    @field_validator(
        "is_student_id_public",
        "is_phone_public",
        "is_contact_email_public",
        mode="before",
    )
    @classmethod
    def reject_null_visibility_flags(cls, value: object) -> object:
        if value is None:
            raise ValueError("Visibility flag cannot be null")
        return value


class UserUpdateRequest(_ProfileUpdateFields):
    """Request body for an admin to update any user."""

    qualification: Qualification | None = Field(
        default=None,
        description=(
            "Membership qualification level. "
            "PENDING: awaiting approval, "
            "ASSOCIATE: approved but limited access, "
            "REGULAR: standard member, "
            "ACTIVE: fully active member with all privileges"
        ),
    )
    generation: str | None = Field(
        default=None,
        description="Generation/cohort identifier",
        examples=["24.5", "25.0"],
    )
    track: MemberTrack | None = Field(
        default=None,
        description=(
            "직군: programmer(프로그래머) 또는 designer(디자이너). "
            "학기 등록 회비 면제 판정에 쓰이므로 운영진만 수정한다."
        ),
    )
    qualification_change_reason: str | None = Field(
        default=None,
        description=(
            "Reason for the qualification change, shown in the user's audit log. "
            "Only meaningful when `qualification` is also provided."
        ),
        examples=["활동 실적 부족으로 정회원 강등"],
    )


class ApproveRequest(BaseModel):
    """Request body for approving a pending user."""

    qualification: Qualification = Field(
        description=(
            "Target qualification level (cannot be PENDING). "
            "ASSOCIATE: basic member, "
            "REGULAR: standard member, "
            "ACTIVE: fully active member"
        )
    )


# === Temporary member import ===
# Roster parsing/validation lives in app/services/roster.py; the schemas
# below are only the response shapes.
class SkippedMember(BaseModel):
    """A roster row that was not created, with a machine reason and a Korean message."""

    name: str = Field(description="Member's name from the roster")
    student_id: str = Field(description="Student ID from the roster")
    reason: str = Field(
        description=(
            "Machine-readable skip reason: "
            "'already_exists' (student_id already in the DB), "
            "'duplicate_in_request' (student_id appeared earlier in the file), "
            "'missing_student_id' / 'missing_name' (the record is missing that field), "
            "or 'invalid' (malformed, e.g. over length)"
        ),
        examples=["already_exists", "missing_student_id"],
    )
    message: str = Field(
        description="Human-readable Korean explanation for the skip",
        examples=['"김와플"의 학번을 찾을 수 없습니다.'],
    )


class TempMemberImportResult(BaseModel):
    """Summary of a temporary member import."""

    created_count: int = Field(description="Number of temporary members created")
    skipped_count: int = Field(description="Number of rows skipped")
    created: list["UserBrief"] = Field(description="The temporary members created")
    skipped: list[SkippedMember] = Field(description="Rows skipped, with reasons")


# === Response ===
class UserBrief(BaseModel):
    """Minimal user information for references in other objects."""

    id: int = Field(description="Unique user identifier")
    name: str = Field(description="User's display name")
    email: str | None = Field(
        description="User's email address (null for temporary members)"
    )
    avatar_url: str | None = Field(description="URL to profile image")

    model_config = {"from_attributes": True}


_PROFILE_VISIBILITY_FLAGS = {
    "student_id": "is_student_id_public",
    "phone": "is_phone_public",
    "contact_email": "is_contact_email_public",
}


class UserDetail(BaseModel):
    """Complete user profile information."""

    id: int = Field(description="Unique user identifier")
    email: str | None = Field(
        description="User's email address (from OAuth provider; null for temporary members)",
        examples=["user@example.com"],
    )
    name: str = Field(
        description="User's display name",
        examples=["John Doe"],
    )
    generation: str | None = Field(
        description=(
            "Generation/cohort identifier. Null for a roster-created temporary "
            "member whose generation wasn't provided in the upload."
        ),
        examples=["24.5", "25.0"],
    )
    qualification: Qualification = Field(
        description=(
            "Membership level determining access. "
            "PENDING < ASSOCIATE < REGULAR < ACTIVE"
        )
    )
    requested_qualification: Qualification | None = Field(
        description="Membership qualification requested during signup",
    )
    privacy_policy_agreed: bool = Field(
        description="Whether personal information collection and use was accepted",
    )
    terms_agreed: bool = Field(
        description="Whether Waffle Studio articles and regulations were accepted",
    )
    email_notifications_agreed: bool = Field(
        description="Whether email information messages were accepted",
    )
    sms_notifications_agreed: bool = Field(
        description="Whether SMS information messages were accepted",
    )
    graduation_status: str | None = Field(
        description=(
            "Graduation status of the user. One of [학부생, 졸업생, 휴학생, 대학원생], "
            "or null for a roster-created temporary member whose graduation status "
            "wasn't provided in the upload."
        ),
        examples=["학부생", "졸업생", "휴학생", "대학원생"],
    )
    track: MemberTrack | None = Field(
        default=None,
        description=("직군: programmer(프로그래머) 또는 designer(디자이너). " "아직 입력되지 않은 회원은 null"),
    )
    is_leader: bool = Field(description="Whether the user has leader privileges")
    is_admin: bool = Field(description="Whether the user has admin privileges")
    is_president: bool = Field(description="Whether the user has president privileges")
    phone: str | None = Field(description="Contact phone number")
    is_phone_public: bool = Field(
        description=(
            "Whether regular and active members and admins can see the current phone number. "
            "Public visibility is limited to these signed-in viewers. Opt-in follows "
            "the field, so admin edits are visible immediately while enabled. "
            "Admins and the profile owner always have access."
        )
    )
    affiliation: str | None = Field(description="Current organization or company")
    bio: str | None = Field(description="Short self-introduction")
    avatar_url: str | None = Field(description="URL to profile image")
    github_username: str | None = Field(description="GitHub username")
    slack_id: str | None = Field(description="Slack member ID")
    websites: list[Website] | None = Field(description="External websites or links")
    student_id: str | None = Field(description="Student ID (e.g., 2021-14205)")
    is_student_id_public: bool = Field(
        description=(
            "Whether regular and active members and admins can see the current student ID. "
            "Public visibility is limited to these signed-in viewers. Opt-in follows "
            "the field, so admin edits are visible immediately while enabled. "
            "Admins and the profile owner always have access."
        )
    )
    department: str | None = Field(description="Department or major")
    contact_email: str | None = Field(
        description="Preferred contact email for notifications"
    )
    is_contact_email_public: bool = Field(
        description=(
            "Whether the current contact email is shared with signed-in regular and "
            "active members and admins. It is public to these viewers by default "
            "unless the profile owner opts out. Admin edits are visible immediately "
            "while sharing is enabled. Admins and the profile owner always have access."
        )
    )
    notification_channel: NotificationChannel = Field(
        description="Preferred notification channel"
    )
    is_temporary: bool = Field(
        description=(
            "Whether this is a temporary member imported from a roster "
            "(only name and student_id populated, no OAuth identity yet)"
        ),
    )
    created_at: int = Field(
        description="Unix timestamp when user was created",
        examples=[1706745600],
    )
    current_projects: list[CurrentProject] = Field(
        default=[],
        description="Projects the user is currently a member of",
    )

    model_config = {"from_attributes": True}

    @classmethod
    def for_viewer(cls, user: "User", viewer: "User") -> "UserDetail":
        detail = cls.model_validate(user)
        if viewer.id == user.id or viewer.has_admin_access:
            return detail
        return detail.model_copy(
            update={
                field: getattr(detail, field) if getattr(detail, flag) else None
                for field, flag in _PROFILE_VISIBILITY_FLAGS.items()
            }
        )


# Resolve the forward reference to UserBrief used in TempMemberImportResult.
TempMemberImportResult.model_rebuild()


# === Active-member roster update (활동회원 명부 갱신) ===
# Parsing/validation/diffing lives in app/services/roster.py and
# app/services/active_roster.py; the schemas below are only the response shapes.
class ActiveRosterCounts(BaseModel):
    """Aggregate counts of the diff between the current and uploaded roster."""

    promoted_count: int = Field(description="정회원 → 활동회원으로 전환되는 회원 수 (신규 임시 회원 승격 포함)")
    demoted_count: int = Field(description="활동회원 → 정회원으로 전환되는 회원 수")
    maintained_count: int = Field(description="활동회원 자격이 유지되는 회원 수")
    new_temporary_count: int = Field(
        description="promoted_count 중 새로 생성되는 임시 회원(is_temporary) 수"
    )


class ActiveRosterPreview(ActiveRosterCounts):
    """Preview of an active-roster update, computed without writing to the DB."""

    reference_date: int = Field(description="자격 변경 기준일 (Unix epoch)")


class ActiveRosterApplyResult(ActiveRosterCounts):
    """Result of an applied active-roster update."""

    reference_date: int = Field(description="자격 변경 기준일 (Unix epoch)")
    promoted: list["UserBrief"] = Field(description="활동회원으로 전환된 회원")
    demoted: list["UserBrief"] = Field(description="정회원으로 전환된 회원")
    created_temporary: list["UserBrief"] = Field(
        description="새로 생성된 임시 회원 (promoted에도 포함됨)"
    )


ActiveRosterApplyResult.model_rebuild()
