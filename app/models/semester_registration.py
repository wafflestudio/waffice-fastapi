from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.config.database import Base
from app.models.base import TimestampMixin
from app.models.enums import FeeExemptionReason, SemesterRegistrationStatus


class SemesterRegistrationPeriod(Base, TimestampMixin):
    """학기별 활동회원 등록 설정. 한 학기에 하나만 존재한다."""

    __tablename__ = "semester_registration_periods"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # "2027-1" 형식. 문자열 정렬이 곧 시간순이 되도록 연도는 네 자리로 쓴다.
    semester = Column(String(10), nullable=False)
    start_date = Column(Date, nullable=False)
    # 마감일 당일까지 등록할 수 있다. 마감 처리로 종료되는 프로젝트 소속의
    # left_at에도 이 날짜가 들어간다.
    end_date = Column(Date, nullable=False)

    project_ids = Column(JSON, nullable=True)
    fee_amount = Column(Integer, nullable=False)
    bank_account = Column(String(200), nullable=False)

    # 이번 학기에 회비를 면제할 역할
    exempt_designer = Column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    exempt_seminar_leader = Column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    # 학부생 서명 수집 여부
    collect_signature = Column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )

    targets = relationship(
        "RegistrationTarget",
        back_populates="period",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    registrations = relationship(
        "SemesterRegistration", back_populates="period", passive_deletes="all"
    )

    __table_args__ = (
        UniqueConstraint("semester", name="uq_semester_registration_periods_semester"),
    )


class RegistrationTarget(Base):
    """등록 기간 생성 시점의 활동회원(ACTIVE) 스냅샷.

    마감 처리가 자격을 REGULAR로 바꾼 뒤에도 미등록 목록과 마감 재실행이 같은
    대상을 기준으로 동작하도록, 현재 자격이 아니라 이 명단을 쓴다.
    """

    __tablename__ = "registration_targets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    period_id = Column(
        Integer,
        ForeignKey("semester_registration_periods.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    period = relationship("SemesterRegistrationPeriod", back_populates="targets")
    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        UniqueConstraint(
            "period_id", "user_id", name="uq_registration_targets_period_user"
        ),
        Index("idx_registration_targets_user", "user_id"),
    )


class SemesterRegistration(Base, TimestampMixin):
    """회원의 학기 등록 신청.

    미제출·미등록은 저장하지 않는다. `RegistrationTarget` 중 이 테이블에 행이
    없는 회원으로 계산한다.
    """

    __tablename__ = "semester_registrations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # 등록 기록이 있는 기간은 삭제할 수 없다 (입금 확인 기록 보존).
    period_id = Column(
        Integer,
        ForeignKey("semester_registration_periods.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    status = Column(
        Enum(SemesterRegistrationStatus),
        nullable=False,
        default=SemesterRegistrationStatus.PENDING,
    )
    wants_kakao_invite = Column(Boolean, nullable=True)
    projects = Column(JSON, nullable=True)
    # Only undo membership changes made by this registration.
    activation = Column(JSON, nullable=True)
    submitted_at = Column(BigInteger, nullable=False)

    # 기간 안에서 유일한 입금자명. 동명이인이면 이름 뒤에 숫자를 붙인다.
    # 회비 단계를 건너뛰는 면제자는 NULL이다.
    depositor_name = Column(String(110), nullable=True)
    # 운영팀원이 입금을 확인한 시각과 확인자. 면제자는 NULL이다.
    payment_confirmed_at = Column(BigInteger, nullable=True)
    payment_confirmed_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # 값이 있으면 회비 면제로 확정된 등록이다.
    exemption_reason = Column(Enum(FeeExemptionReason), nullable=True)

    period = relationship("SemesterRegistrationPeriod", back_populates="registrations")
    user = relationship("User", foreign_keys=[user_id])
    payment_confirmed_by = relationship("User", foreign_keys=[payment_confirmed_by_id])

    __table_args__ = (
        UniqueConstraint(
            "period_id", "user_id", name="uq_semester_registrations_period_user"
        ),
        UniqueConstraint(
            "period_id",
            "depositor_name",
            name="uq_semester_registrations_period_depositor",
        ),
        Index("idx_semester_registrations_period_status", "period_id", "status"),
        Index("idx_semester_registrations_user", "user_id"),
        Index("idx_semester_registrations_confirmed_by", "payment_confirmed_by_id"),
    )


class MemberSignature(Base, TimestampMixin):
    """학생자치공간 회원명부 제출용 회원 서명(PNG). 회원당 1개.

    회장이 활동증명서에 쓰는 `CertificateSignature`와는 용도가 달라 분리한다.
    """

    __tablename__ = "member_signatures"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    object_key = Column(String(500), nullable=False)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (UniqueConstraint("user_id", name="uq_member_signatures_user_id"),)


class DepositorReservation(Base):
    """송금 전에 입금자명을 확보한다. 예약만으로는 제출로 집계하지 않는다."""

    __tablename__ = "depositor_reservations"
    period_id = Column(
        Integer,
        ForeignKey("semester_registration_periods.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name = Column(String(110), nullable=False)
    __table_args__ = (
        UniqueConstraint("period_id", "name", name="uq_depositor_period_name"),
    )
