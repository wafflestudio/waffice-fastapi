import time
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.exceptions import AppError, ForbiddenError, NotFoundError
from app.models import (
    AuditAction,
    FeeExemptionReason,
    GraduationStatus,
    MemberRole,
    MemberSignature,
    MemberTrack,
    Project,
    ProjectMember,
    ProjectStatus,
    Qualification,
    RegistrationTarget,
    SemesterRegistration,
    SemesterRegistrationPeriod as Period,
    SemesterRegistrationStatus as Status,
    User,
)
from app.models.semester_registration import DepositorReservation
from app.schemas.registration import PeriodCreate, RegistrationView, Submission
from app.services.audit_log import AuditLogService
from app.services.member import MemberService
from app.services.qualification import QualificationService


def today():
    return datetime.now(ZoneInfo("Asia/Seoul")).date()


def projects_for(db, ids, *, lock=False):
    query = (
        db.query(Project)
        .filter(
            Project.id.in_(ids),
            Project.deleted_at.is_(None),
            Project.status != ProjectStatus.ENDED,
            Project.is_admin_team.is_(False),
        )
        .order_by(Project.id)
    )
    return (query.with_for_update() if lock else query).all()


def create_period(db: Session, body: PeriodCreate):
    # Use a locking read for concurrent period creation and overlapping dates.
    periods = db.query(Period).with_for_update().all()
    if any(
        p.semester == body.semester
        or (p.start_date <= body.end_date and body.start_date <= p.end_date)
        for p in periods
    ):
        raise AppError(
            "PERIOD_CONFLICT", "Duplicate semester or overlapping dates", 409
        )
    if len(projects_for(db, body.project_ids, lock=True)) != len(body.project_ids):
        raise AppError("INVALID_PROJECT", "Unavailable project")
    period = Period(**body.model_dump())
    db.add(period)
    db.flush()
    active = (
        db.query(User.id)
        .filter(User.qualification == Qualification.ACTIVE, User.deleted_at.is_(None))
        .all()
    )
    db.add_all(RegistrationTarget(period_id=period.id, user_id=uid) for uid, in active)
    db.commit()
    return period.id


def get_period(db, period_id, *, require_open=True):
    period = (
        db.query(Period)
        .filter_by(id=period_id)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if not period:
        raise NotFoundError("Registration period not found")
    if require_open and not period.start_date <= today() <= period.end_date:
        raise AppError("REGISTRATION_CLOSED", "Registration period is closed", 409)
    if (
        not require_open
        and db.query(Period.id)
        .filter(Period.start_date > period.end_date, Period.start_date <= today())
        .first()
    ):
        raise AppError(
            "PERIOD_SUPERSEDED", "A newer registration period has started", 409
        )
    return period


class MemberForm:
    def __init__(self, db: Session, period: Period, user_id: int, *, lock=False):
        self.db = db
        self.period = period

        def read(model, **keys):
            query = db.query(model).filter_by(**keys).populate_existing()
            return (query.with_for_update() if lock else query).one_or_none()

        self.user = read(User, id=user_id, deleted_at=None)
        if (
            not self.user
            or self.user.is_temporary
            or self.user.qualification
            not in (Qualification.REGULAR, Qualification.ACTIVE)
        ):
            raise ForbiddenError()
        keys = dict(period_id=period.id, user_id=user_id)
        self.entry = read(SemesterRegistration, **keys)
        self.signature = read(MemberSignature, user_id=user_id)
        self.reservation = read(DepositorReservation, **keys)
        self.options = projects_for(db, period.project_ids or [], lock=lock)

    @property
    def exemption(self):
        if self.entry:
            return self.entry.exemption_reason
        if self.period.exempt_designer and self.user.track == MemberTrack.DESIGNER:
            return FeeExemptionReason.DESIGNER
        return None

    @property
    def needs_signature(self):
        return (
            self.period.collect_signature
            and self.user.graduation_status == GraduationStatus.UNDERGRADUATE
        )

    def view(self):
        p, r = self.period, self.entry
        return RegistrationView(
            period_id=p.id,
            semester=p.semester,
            start_date=p.start_date,
            end_date=p.end_date,
            is_open=p.start_date <= today() <= p.end_date,
            available_projects=[dict(id=x.id, name=x.name) for x in self.options],
            projects=(r.projects if r else None) or [],
            wants_kakao_invite=r.wants_kakao_invite if r else None,
            signature_required=self.needs_signature,
            has_signature=self.signature is not None,
            exemption_reason=self.exemption,
            fee_amount=0 if self.exemption else p.fee_amount,
            bank_account=None if self.exemption else p.bank_account,
            depositor_name=(
                r.depositor_name
                if r
                else (
                    self.reservation.name
                    if self.reservation and not self.exemption
                    else None
                )
            ),
            status=r.status if r else None,
            submitted_at=r.submitted_at if r else None,
        )

    def reserve(self):
        if self.entry or self.reservation or self.exemption:
            return
        # The period lock serializes assignments. Use DB collation for names.
        for suffix in ["", *range(1, 10)]:
            name = f"{self.user.name.strip()}{suffix}"
            if (
                not self.db.query(DepositorReservation)
                .filter_by(period_id=self.period.id, name=name)
                .with_for_update()
                .first()
            ):
                self.reservation = DepositorReservation(
                    period_id=self.period.id, user_id=self.user.id, name=name
                )
                self.db.add(self.reservation)
                return
        raise AppError("DEPOSITOR_NAME_EXHAUSTED", "Contact an administrator", 409)

    def submit(self, body: Submission):
        if self.entry and self.entry.status == Status.REJECTED:
            raise AppError("REGISTRATION_REJECTED", "Contact an administrator", 409)
        if not self.user.graduation_status or not (self.user.department or "").strip():
            raise AppError(
                "PROFILE_INCOMPLETE", "Update department and graduation status first"
            )
        if self.needs_signature and not self.signature:
            raise AppError("SIGNATURE_REQUIRED", "Upload a signature first")
        ids = {x.project_id for x in body.projects}
        if len(ids) != len(body.projects) or not ids.issubset(
            {x.id for x in self.options}
        ):
            raise AppError("INVALID_PROJECT", "Duplicate or unavailable project")
        choices = [x.model_dump() for x in body.projects]
        action = AuditAction.SEMESTER_REGISTRATION_UPDATED
        if not self.entry:
            reason = self.exemption
            if not reason and (
                not body.payment_checked
                or not self.reservation
                or body.depositor_name != self.reservation.name
            ):
                raise AppError(
                    "PAYMENT_REQUIRED",
                    "Confirm transfer using the reserved depositor name",
                )
            self.entry = SemesterRegistration(
                period_id=self.period.id,
                user_id=self.user.id,
                submitted_at=int(time.time()),
                exemption_reason=reason,
                depositor_name=None if reason else self.reservation.name,
                status=Status.CONFIRMED if reason else Status.PENDING,
            )
            self.db.add(self.entry)
            action = AuditAction.SEMESTER_REGISTRATION_SUBMITTED
        elif (
            body.depositor_name is not None
            and body.depositor_name != self.entry.depositor_name
        ):
            raise AppError("DEPOSITOR_LOCKED", "Cannot change the depositor name", 409)
        previous = self.entry.projects or []
        if "projects" not in body.model_fields_set:
            choices = previous
        self.entry.wants_kakao_invite = body.wants_kakao_invite
        self.entry.projects = choices
        self.log(action, self.user.id)
        if action == AuditAction.SEMESTER_REGISTRATION_SUBMITTED and self.exemption:
            self.log(AuditAction.SEMESTER_REGISTRATION_EXEMPTED, self.user.id)
        if self.entry.status == Status.CONFIRMED:
            if action == AuditAction.SEMESTER_REGISTRATION_SUBMITTED:
                self.activate(self.user.id)
            elif previous != choices:
                self.sync_projects(self.user.id, previous)

    def log(self, action, actor_id):
        AuditLogService.log(
            self.db,
            user_id=self.user.id,
            actor_id=actor_id,
            action=action,
            payload={"period_id": self.period.id, "semester": self.period.semester},
        )

    def activate(self, actor_id):
        promoted = QualificationService.promote_to_active(
            self.db, self.user, actor_id=actor_id
        )
        self.entry.activation = {"promoted": promoted, "changes": {}}
        self.sync_projects(actor_id, [])

    def undo_project(self, actor_id, change):
        member = (
            self.db.query(ProjectMember)
            .filter_by(id=change["id"], user_id=self.user.id)
            .populate_existing()
            .with_for_update()
            .one_or_none()
        )
        if not member or member.left_at is not None:
            return
        if (
            member.project.is_admin_team
            or member.position != change["position"]
            or member.role.value != change["role"]
        ):
            raise AppError(
                "MEMBERSHIP_CHANGED",
                "Project membership changed since confirmation",
                409,
            )
        if change["created"]:
            # A registration can only create ordinary members, never leaders.
            MemberService.remove(self.db, member, actor_id, enforce_guards=False)
        else:
            MemberService.change(self.db, member, actor_id, position=change["before"])

    def sync_projects(self, actor_id, previous):
        state = self.entry.activation or {}
        changes = dict(state.get("changes", {}))
        selected = {
            str(x["project_id"]): x["position"] for x in self.entry.projects or []
        }
        prior = {str(x["project_id"]): x["position"] for x in previous}
        available = {x.id for x in self.options}
        for key in changes.keys() - selected.keys():
            self.undo_project(actor_id, changes.pop(key))
        for key, position in selected.items():
            if prior.get(key) == position:
                continue
            pid = int(key)
            if pid not in available:
                raise AppError("INVALID_PROJECT", "Project no longer available", 409)
            member = (
                self.db.query(ProjectMember)
                .filter_by(project_id=pid, user_id=self.user.id, left_at=None)
                .populate_existing()
                .with_for_update()
                .first()
            )
            if key in changes and (
                not member
                or member.id != changes[key]["id"]
                or member.role.value != changes[key]["role"]
                or member.position != changes[key]["position"]
            ):
                raise AppError(
                    "MEMBERSHIP_CHANGED",
                    "Project membership changed since confirmation",
                    409,
                )
            created = member is None
            before = member.position if member else None
            if created:
                member = MemberService.add(
                    self.db, pid, self.user.id, MemberRole.MEMBER, position, actor_id
                )
                member.joined_at = today()
            elif before != position:
                MemberService.change(self.db, member, actor_id, position=position)
            else:
                continue
            changes[key] = {
                **changes.get(
                    key,
                    dict(
                        id=member.id,
                        role=member.role.value,
                        created=created,
                        before=before,
                    ),
                ),
                "position": position,
            }
        self.entry.activation = {**state, "changes": changes}

    def unconfirm(self, actor_id):
        if (
            not self.entry
            or self.entry.status != Status.CONFIRMED
            or not self.entry.payment_confirmed_at
            or self.entry.exemption_reason
        ):
            raise AppError("NOT_PAID", "Only confirmed payments can be reverted", 409)
        state = self.entry.activation or {}
        for change in state.get("changes", {}).values():
            self.undo_project(actor_id, change)
        if state.get("promoted") and self.user.qualification == Qualification.ACTIVE:
            QualificationService.demote_to_regular(
                self.db, self.user, actor_id=actor_id, reason="입금 확인 취소"
            )
        self.entry.activation = None
        self.entry.status = Status.PENDING
        self.entry.payment_confirmed_at = self.entry.payment_confirmed_by_id = None
        self.log(AuditAction.SEMESTER_REGISTRATION_RESTORED, actor_id)

    def confirm(self, actor_id):
        if not self.entry or self.entry.status != Status.PENDING:
            raise AppError("NOT_PENDING", "Only pending payments can be confirmed", 409)
        self.entry.status = Status.CONFIRMED
        self.entry.payment_confirmed_at = int(time.time())
        self.entry.payment_confirmed_by_id = actor_id
        self.log(AuditAction.SEMESTER_REGISTRATION_PAYMENT_CONFIRMED, actor_id)
        self.activate(actor_id)
