import os
from io import BytesIO
from uuid import uuid4

from fastapi import APIRouter, Depends, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.deps.auth import require_admin, require_regular
from app.exceptions import AppError, NotFoundError, ObjectStorageError
from app.models import MemberSignature, SemesterRegistration, User
from app.schemas import Response
from app.schemas.registration import (
    PaymentBatch,
    PaymentRow,
    PeriodCreate,
    RegistrationView,
    Submission,
)
from app.services.object_storage import OCIObjectStorageService
from app.services.registration import (
    MemberForm,
    Period,
    create_period,
    get_period,
    today,
)

router = APIRouter()


@router.post("/periods", status_code=201)
def configure(
    body: PeriodCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response[int]:
    return Response(data=create_period(db, body))


@router.get("/current")
def current(
    user: User = Depends(require_regular), db: Session = Depends(get_db)
) -> Response[RegistrationView]:
    day = today()
    period = (
        db.query(Period)
        .filter(Period.start_date <= day, Period.end_date >= day)
        .order_by(Period.start_date.desc())
        .first()
    )
    return Response(data=MemberForm(db, period, user.id).view() if period else None)


@router.get("/{period_id}/me")
def mine(
    period_id: int, user: User = Depends(require_regular), db: Session = Depends(get_db)
) -> Response[RegistrationView]:
    period = db.get(Period, period_id)
    if not period:
        raise NotFoundError()
    return Response(data=MemberForm(db, period, user.id).view())


@router.put("/{period_id}/me/depositor")
def reserve_depositor(
    period_id: int, user: User = Depends(require_regular), db: Session = Depends(get_db)
) -> Response[RegistrationView]:
    form = MemberForm(db, get_period(db, period_id), user.id, lock=True)
    form.reserve()
    data = form.view()
    db.commit()
    return Response(data=data)


@router.put("/{period_id}/me")
def submit(
    period_id: int,
    body: Submission,
    user: User = Depends(require_regular),
    db: Session = Depends(get_db),
) -> Response[RegistrationView]:
    form = MemberForm(db, get_period(db, period_id), user.id, lock=True)
    form.submit(body)
    data = form.view()
    db.commit()
    return Response(data=data)


def signature_png(file: UploadFile) -> bytes:
    raw = file.file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise AppError("SIGNATURE_TOO_LARGE", "Maximum size is 2 MiB", 413)
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            if image.width * image.height > 4000000 or image.is_animated:
                raise ValueError()
            rgba = image.convert("RGBA")
            canvas = Image.new("RGB", image.size, "white")
            canvas.paste(rgba, mask=rgba.getchannel("A"))
            low, high = canvas.convert("L").getextrema()
            if high - low < 20:
                raise ValueError()
            out = BytesIO()
            rgba.info.clear()
            rgba.save(out, format="PNG")
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(
            "INVALID_SIGNATURE", "Expected a nonblank PNG signature"
        ) from exc


@router.put("/{period_id}/me/signature")
def upload_signature(
    period_id: int,
    file: UploadFile,
    user: User = Depends(require_regular),
    db: Session = Depends(get_db),
) -> Response[RegistrationView]:
    period = db.get(Period, period_id)
    if not period:
        raise NotFoundError()
    if not period.start_date <= today() <= period.end_date:
        raise AppError("REGISTRATION_CLOSED", "Registration period is closed", 409)
    if not MemberForm(db, period, user.id).needs_signature:
        raise AppError(
            "SIGNATURE_NOT_REQUIRED", "Not collecting signatures for this member"
        )
    png = signature_png(file)
    bucket = os.getenv("OCI_MEMBER_SIGNATURE_BUCKET")
    if not bucket or bucket == os.getenv("OCI_BUCKET"):
        raise ObjectStorageError("Configure a separate private member signature bucket")
    storage = OCIObjectStorageService()
    storage.bucket = bucket
    key = f"member-signatures/{uuid4()}.png"
    storage.upload_bytes(key, png, "image/png")
    try:
        form = MemberForm(db, get_period(db, period_id), user.id, lock=True)
        if not form.needs_signature:
            raise AppError(
                "SIGNATURE_NOT_REQUIRED", "Not collecting signatures for this member"
            )
        old_key = form.signature.object_key if form.signature else None
        if not form.signature:
            form.signature = MemberSignature(user_id=user.id)
            db.add(form.signature)
        form.signature.object_key = key
        data = form.view()
        db.commit()
    except Exception:
        db.rollback()
        storage.delete_object(key)
        raise
    if old_key:
        storage.delete_object(old_key)
    return Response(data=data)


@router.post("/{period_id}/confirm")
def confirm_payments(
    period_id: int,
    body: PaymentBatch,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response[list[int]]:
    ids = sorted(set(body.user_ids))
    try:
        period = get_period(db, period_id, require_open=False)
        for uid in ids:
            MemberForm(db, period, uid, lock=True).confirm(admin.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return Response(data=ids)


@router.get("/{period_id}/payments")
def payments(
    period_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
) -> Response[list[PaymentRow]]:
    if not db.get(Period, period_id):
        raise NotFoundError()
    rows = (
        db.query(SemesterRegistration, User.name)
        .join(User, User.id == SemesterRegistration.user_id)
        .filter(SemesterRegistration.period_id == period_id, User.deleted_at.is_(None))
        .order_by(SemesterRegistration.id)
        .all()
    )
    return Response(
        data=[
            PaymentRow(
                user_id=r.user_id,
                name=name,
                depositor_name=r.depositor_name,
                status=r.status,
                exemption_reason=r.exemption_reason,
                wants_kakao_invite=r.wants_kakao_invite,
                submitted_at=r.submitted_at,
            )
            for r, name in rows
        ]
    )


@router.delete("/{period_id}/confirm/{user_id}")
def undo_confirmation(
    period_id: int,
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response[int]:
    try:
        period = get_period(db, period_id, require_open=False)
        MemberForm(db, period, user_id, lock=True).unconfirm(admin.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return Response(data=user_id)
