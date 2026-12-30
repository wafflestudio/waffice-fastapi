"""학기 등록 모델의 DB 제약 테스트.

서비스 로직이 기대는 제약(중복 신청·입금자명 충돌 방지, 기간 삭제 시 동작)을
실제 마이그레이션으로 만든 스키마에서 고정한다.
"""

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AuditAction,
    MemberSignature,
    RegistrationTarget,
    SemesterRegistration,
    SemesterRegistrationPeriod,
    SemesterRegistrationStatus,
    User,
)
from app.models.semester_registration import DepositorReservation
from app.services import AuditLogService


def _period(db: Session, semester: str = "2027-1") -> SemesterRegistrationPeriod:
    period = SemesterRegistrationPeriod(
        semester=semester,
        start_date=date(2027, 2, 20),
        end_date=date(2027, 3, 7),
        fee_amount=30000,
        bank_account="테스트은행 000-0000 (와플스튜디오)",
    )
    db.add(period)
    db.commit()
    return period


def _registration(period, user, depositor_name=None) -> SemesterRegistration:
    return SemesterRegistration(
        period_id=period.id,
        user_id=user.id,
        submitted_at=1_800_000_000,
        depositor_name=depositor_name,
    )


def _assert_rejected(db: Session, *rows) -> None:
    db.add_all(rows)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_defaults(db: Session, active_user: User):
    period = _period(db)
    registration = _registration(period, active_user, "홍길동")
    db.add(registration)
    db.commit()
    db.refresh(period)
    db.refresh(registration)

    assert period.exempt_designer is False
    assert period.exempt_seminar_leader is False
    assert period.collect_signature is False
    assert registration.status == SemesterRegistrationStatus.PENDING
    assert registration.exemption_reason is None


def test_semester_is_unique(db: Session):
    _period(db)
    with pytest.raises(IntegrityError):
        _period(db)
    db.rollback()


def test_member_registers_once_per_period(db: Session, active_user: User):
    period, next_period = _period(db), _period(db, "2027-2")
    db.add_all(
        [_registration(period, active_user), _registration(next_period, active_user)]
    )
    db.commit()

    _assert_rejected(db, _registration(period, active_user))


def test_target_is_unique_per_period(db: Session, active_user: User):
    period = _period(db)
    db.add(RegistrationTarget(period_id=period.id, user_id=active_user.id))
    db.commit()

    _assert_rejected(
        db, RegistrationTarget(period_id=period.id, user_id=active_user.id)
    )


def test_depositor_name_is_unique_within_period(
    db: Session, active_user: User, regular_user: User
):
    period, next_period = _period(db), _period(db, "2027-2")
    db.add_all(
        [
            _registration(period, active_user, "홍길동"),
            _registration(next_period, regular_user, "홍길동"),
        ]
    )
    db.commit()

    _assert_rejected(db, _registration(period, regular_user, "홍길동"))


def test_exempt_members_can_share_null_depositor_name(
    db: Session, active_user: User, regular_user: User
):
    period = _period(db)
    db.add_all(
        [_registration(period, active_user), _registration(period, regular_user)]
    )
    db.commit()

    assert db.query(SemesterRegistration).count() == 2


def test_period_with_registrations_cannot_be_deleted(db: Session, active_user: User):
    period = _period(db)
    db.add(_registration(period, active_user))
    db.commit()

    db.delete(period)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_deleting_unused_period_clears_targets(db: Session, active_user: User):
    period = _period(db)
    db.add(RegistrationTarget(period_id=period.id, user_id=active_user.id))
    db.commit()

    db.delete(period)
    db.commit()

    assert db.query(RegistrationTarget).count() == 0


def test_member_has_one_signature(db: Session, active_user: User):
    db.add(MemberSignature(user_id=active_user.id, object_key="a.png"))
    db.commit()

    _assert_rejected(db, MemberSignature(user_id=active_user.id, object_key="b.png"))


@pytest.mark.parametrize(
    "action", [a for a in AuditAction if a.name.startswith("SEMESTER_REGISTRATION_")]
)
def test_audit_log_accepts_registration_actions(
    db: Session, active_user: User, action: AuditAction
):
    log = AuditLogService.log(db, active_user.id, action, {})
    db.commit()

    assert log.action == action


def test_reservations_are_unique_and_do_not_count_as_submissions(
    db: Session, active_user: User, regular_user: User
):
    period = _period(db)

    def reserve(user, name):
        return DepositorReservation(period_id=period.id, user_id=user.id, name=name)

    db.add(reserve(active_user, "홍길동"))
    db.commit()
    _assert_rejected(db, reserve(regular_user, "홍길동"))
    _assert_rejected(db, reserve(active_user, "홍길동1"))
    assert db.query(SemesterRegistration).count() == 0

    db.delete(period)
    db.commit()
    assert db.query(DepositorReservation).count() == 0
