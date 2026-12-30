"""활동회원 자격(ACTIVE) 부여·해제와 그 감사 로그를 한곳에서 처리한다.

활동회원 명부 xlsx 일괄 갱신(`ActiveRosterService.apply`)과 학기 등록
(입금 확인 시 승격, 등록 마감 시 강등)이 같은 규칙과 같은 로그 형식을
쓰도록 공유하는 헬퍼다. 커밋하지 않고 flush까지만 하므로 호출자의
트랜잭션 안에서 조합해 쓴다.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditAction, Qualification, User
from app.services.audit_log import AuditLogService

ACTIVE_REGISTERED_REASON = "활동회원 등록"
ACTIVE_ENDED_REASON = "활동 기간 종료"


class QualificationService:
    @staticmethod
    def promote_to_active(
        db: Session,
        user: User,
        *,
        actor_id: int | None,
        reason: str = ACTIVE_REGISTERED_REASON,
        created_at: int | None = None,
    ) -> bool:
        """`user`를 ACTIVE로 바꾸고 QUALIFICATION_CHANGED 로그를 남긴다.

        이미 ACTIVE면 아무것도 하지 않고 False를 반환한다 (로그도 남기지
        않음). `created_at`을 주면 로그 시각을 그 시각으로 기록한다.
        """
        return _change(
            db,
            user,
            Qualification.ACTIVE,
            actor_id=actor_id,
            reason=reason,
            created_at=created_at,
        )

    @staticmethod
    def demote_to_regular(
        db: Session,
        user: User,
        *,
        actor_id: int | None,
        reason: str = ACTIVE_ENDED_REASON,
        created_at: int | None = None,
    ) -> bool:
        """`user`를 REGULAR로 바꾸고 QUALIFICATION_CHANGED 로그를 남긴다.

        이미 REGULAR면 아무것도 하지 않고 False를 반환한다.
        """
        return _change(
            db,
            user,
            Qualification.REGULAR,
            actor_id=actor_id,
            reason=reason,
            created_at=created_at,
        )


def _change(
    db: Session,
    user: User,
    target: Qualification,
    *,
    actor_id: int | None,
    reason: str,
    created_at: int | None,
) -> bool:
    old_qualification = user.qualification
    if old_qualification == target:
        return False

    user.qualification = target
    AuditLogService.log(
        db,
        user_id=user.id,
        action=AuditAction.QUALIFICATION_CHANGED,
        payload={
            "from": old_qualification.value,
            "to": target.value,
            "reason": reason,
        },
        actor_id=actor_id,
        created_at=created_at,
    )
    return True
