"""Tests for QualificationService: 활동회원 자격 부여·해제와 감사 로그.

활동회원 명부 xlsx 일괄 갱신과 학기 등록이 함께 쓰는 헬퍼라서, 로그 형식
(from/to/reason)과 "이미 같은 자격이면 아무것도 하지 않는다"는 규칙을
여기서 고정한다.
"""

from sqlalchemy.orm import Session

from app.models import AuditAction, Qualification, User
from app.services import AuditLogService, QualificationService, UserService


def _make_user(db: Session, qualification: Qualification) -> User:
    return UserService.create(
        db,
        google_id=f"qual-{qualification.value}",
        email=f"qual-{qualification.value}@example.com",
        name="자격테스트",
        qualification=qualification,
    )


def _qualification_logs(db: Session, user: User):
    return [
        log
        for log in AuditLogService.list_by_user(db, user.id)
        if log.action == AuditAction.QUALIFICATION_CHANGED
    ]


def test_promote_to_active_changes_qualification_and_logs(
    db: Session, admin_user: User
):
    user = _make_user(db, Qualification.REGULAR)

    changed = QualificationService.promote_to_active(
        db, user, actor_id=admin_user.id, created_at=1_700_000_000
    )
    db.commit()

    assert changed is True
    db.refresh(user)
    assert user.qualification == Qualification.ACTIVE
    (log,) = _qualification_logs(db, user)
    assert log.payload == {"from": "regular", "to": "active", "reason": "활동회원 등록"}
    assert log.actor_id == admin_user.id
    assert log.created_at == 1_700_000_000


def test_promote_to_active_is_noop_for_active_user(db: Session):
    user = _make_user(db, Qualification.ACTIVE)

    changed = QualificationService.promote_to_active(db, user, actor_id=None)
    db.commit()

    assert changed is False
    assert _qualification_logs(db, user) == []


def test_demote_to_regular_changes_qualification_and_logs(
    db: Session, admin_user: User
):
    user = _make_user(db, Qualification.ACTIVE)

    changed = QualificationService.demote_to_regular(
        db, user, actor_id=admin_user.id, reason="학기 등록 마감"
    )
    db.commit()

    assert changed is True
    db.refresh(user)
    assert user.qualification == Qualification.REGULAR
    (log,) = _qualification_logs(db, user)
    assert log.payload == {"from": "active", "to": "regular", "reason": "학기 등록 마감"}


def test_demote_to_regular_is_noop_for_regular_user(db: Session):
    user = _make_user(db, Qualification.REGULAR)

    changed = QualificationService.demote_to_regular(db, user, actor_id=None)
    db.commit()

    assert changed is False
    assert _qualification_logs(db, user) == []
