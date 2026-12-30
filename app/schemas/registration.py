from datetime import date

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StrictBool,
    model_validator,
)

from app.models import FeeExemptionReason, SemesterRegistrationStatus


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PeriodCreate(Input):
    semester: str = Field(pattern=r"^\d{4}-[12]$")
    start_date: date
    end_date: date
    fee_amount: int = Field(gt=0, le=2147483647)
    bank_account: str = Field(min_length=1, max_length=200)
    exempt_designer: bool = False
    collect_signature: bool = False
    project_ids: list[PositiveInt] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_period(self):
        if self.end_date < self.start_date or len(set(self.project_ids)) != len(
            self.project_ids
        ):
            raise ValueError("Invalid date range or duplicate project")
        return self


class ProjectChoice(Input):
    project_id: PositiveInt
    position: str = Field(min_length=1, max_length=50)


class Submission(Input):
    wants_kakao_invite: StrictBool
    projects: list[ProjectChoice] = Field(default_factory=list)
    payment_checked: StrictBool = False
    depositor_name: str | None = Field(default=None, max_length=110)


class ProjectOption(BaseModel):
    id: int
    name: str


class RegistrationView(BaseModel):
    period_id: int
    semester: str
    start_date: date
    end_date: date
    is_open: bool
    available_projects: list[ProjectOption]
    projects: list[ProjectChoice]
    wants_kakao_invite: bool | None
    signature_required: bool
    has_signature: bool
    exemption_reason: FeeExemptionReason | None
    fee_amount: int
    bank_account: str | None
    depositor_name: str | None
    status: SemesterRegistrationStatus | None
    submitted_at: int | None


class PaymentBatch(Input):
    user_ids: list[PositiveInt] = Field(min_length=1, max_length=200)


class PaymentRow(BaseModel):
    user_id: int
    name: str
    depositor_name: str | None
    status: SemesterRegistrationStatus
    exemption_reason: FeeExemptionReason | None
    wants_kakao_invite: bool | None
    submitted_at: int
