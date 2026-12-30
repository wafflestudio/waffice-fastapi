from datetime import timedelta
from io import BytesIO
from unittest.mock import Mock

import pytest
from PIL import Image

from app.models import (
    MemberRole,
    MemberSignature,
    MemberTrack,
    Project,
    ProjectMember,
    Qualification,
    RegistrationTarget,
    SemesterRegistration,
    SemesterRegistrationPeriod,
)
from app.services.registration import today

ROOT = "/semester-registrations"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def period(db, regular_user):
    regular_user.department = "언어학과"
    row = SemesterRegistrationPeriod(
        semester="2027-1",
        start_date=today(),
        end_date=today(),
        fee_amount=30000,
        bank_account="test",
    )
    db.add(row)
    db.commit()
    return row


def test_period(client, db, admin_token, active_user, regular_token, associate_token):
    body = dict(
        semester="2027-1",
        start_date=str(today()),
        end_date=str(today()),
        fee_amount=30000,
        bank_account="test",
    )
    assert (
        client.get(ROOT + "/current", headers=auth(regular_token)).json()["data"]
        is None
    )
    assert (
        client.get(ROOT + "/current", headers=auth(associate_token)).status_code == 403
    )
    assert (
        client.post(
            ROOT + "/periods", headers=auth(regular_token), json=body
        ).status_code
        == 403
    )
    result = client.post(ROOT + "/periods", headers=auth(admin_token), json=body)
    assert result.status_code == 201
    assert (
        db.query(RegistrationTarget)
        .filter_by(user_id=active_user.id, period_id=result.json()["data"])
        .one()
    )
    assert (
        client.post(ROOT + "/periods", headers=auth(admin_token), json=body).status_code
        == 409
    )


def test_payment(client, db, period, regular_user, regular_token, admin_token):
    url = f"{ROOT}/{period.id}/me"
    headers = auth(regular_token)
    name = client.put(url + "/depositor", headers=headers).json()["data"][
        "depositor_name"
    ]
    body = dict(wants_kakao_invite=False, depositor_name=name)
    assert (
        client.put(url, headers=headers, json=body).json()["error"]
        == "PAYMENT_REQUIRED"
    )
    body.update(payment_checked=True)
    assert (
        client.put(
            url, headers=headers, json={**body, "depositor_name": "wrong"}
        ).status_code
        == 400
    )
    result = client.put(url, headers=headers, json=body).json()["data"]
    assert result["status"] == "pending"
    assert regular_user.qualification == Qualification.REGULAR
    confirm = f"{ROOT}/{period.id}/confirm"
    batch = dict(user_ids=[regular_user.id])
    assert client.post(confirm, headers=headers, json=batch).status_code == 403
    assert (
        client.post(confirm, headers=auth(admin_token), json=batch).status_code == 200
    )
    assert regular_user.qualification == Qualification.ACTIVE
    body.update(wants_kakao_invite=True)
    updated = client.put(url, headers=headers, json=body).json()["data"]
    assert updated["status"] == "confirmed" and updated["wants_kakao_invite"]
    assert db.query(SemesterRegistration).one().payment_confirmed_at


def test_reservations(
    client, db, period, regular_token, regular_user, active_token, active_user
):
    regular_user.name = active_user.name = "홍길동"
    db.commit()
    url = f"{ROOT}/{period.id}/me/depositor"
    for token, expected in [
        (regular_token, "홍길동"),
        (active_token, "홍길동1"),
        (regular_token, "홍길동"),
    ]:
        assert (
            client.put(url, headers=auth(token)).json()["data"]["depositor_name"]
            == expected
        )
    assert db.query(SemesterRegistration).count() == 0


def test_exempt_projects(client, db, period, regular_token, regular_user):
    project = Project(name="팀", started_at=today())
    admin = Project(name="운영팀", started_at=today(), is_admin_team=True)
    db.add_all([project, admin])
    db.flush()
    period.project_ids = [project.id, admin.id]
    period.exempt_designer = True
    regular_user.track = MemberTrack.DESIGNER
    db.commit()
    url = f"{ROOT}/{period.id}/me"
    headers = auth(regular_token)
    body = dict(
        wants_kakao_invite=True, projects=[dict(project_id=admin.id, position="서버")]
    )
    assert (
        client.put(url, headers=headers, json=body).json()["error"] == "INVALID_PROJECT"
    )
    body["projects"][0]["project_id"] = project.id
    for _ in range(2):
        data = client.put(url, headers=headers, json=body).json()["data"]
        assert data["status"] == "confirmed" and data["exemption_reason"] == "designer"
        assert data["bank_account"] is None and data["depositor_name"] is None
    assert db.query(ProjectMember).one().project_id == project.id
    edited = client.put(url, headers=headers, json={"wants_kakao_invite": False})
    assert edited.json()["data"]["projects"] == body["projects"]
    body["projects"] = []
    assert client.put(url, headers=headers, json=body).status_code == 200
    assert db.query(ProjectMember).one().left_at is not None
    assert regular_user.qualification == Qualification.ACTIVE


def test_signature(client, db, period, regular_token, monkeypatch):
    period.collect_signature = True
    db.commit()
    headers = auth(regular_token)
    url = f"{ROOT}/{period.id}/me"
    body = dict(wants_kakao_invite=True)
    assert (
        client.put(url, headers=headers, json=body).json()["error"]
        == "SIGNATURE_REQUIRED"
    )
    storage = Mock()
    monkeypatch.setenv("OCI_MEMBER_SIGNATURE_BUCKET", "private-test")
    monkeypatch.setattr(
        "app.routes.registration.OCIObjectStorageService", lambda: storage
    )

    def upload(raw):
        return client.put(
            url + "/signature",
            headers=headers,
            files={"file": ("a.png", raw, "image/png")},
        )

    assert upload(b"fake").status_code == 400
    png = BytesIO()
    image = Image.new("RGB", (40, 30), "white")
    image.putpixel((10, 10), (0, 0, 0))
    image.save(png, format="PNG")
    assert upload(png.getvalue()).json()["data"]["has_signature"]
    key = db.query(MemberSignature).one().object_key
    assert upload(png.getvalue()).status_code == 200
    storage.delete_object.assert_called_once_with(key)
    assert key not in client.get(url, headers=headers).text
    assert db.query(MemberSignature).count() == 1


def test_closed(client, db, period, regular_token):
    period.start_date = period.end_date = today() - timedelta(days=1)
    db.commit()
    url = f"{ROOT}/{period.id}/me"
    assert not client.get(url, headers=auth(regular_token)).json()["data"]["is_open"]
    assert (
        client.put(
            url, headers=auth(regular_token), json=dict(wants_kakao_invite=True)
        ).status_code
        == 409
    )


@pytest.mark.parametrize("was_active", [True, False])
def test_revert_and_batch_rollback(
    client, db, period, regular_user, regular_token, admin_token, was_active
):
    project = Project(name="팀", started_at=today())
    db.add(project)
    db.flush()
    period.project_ids = [project.id]
    if was_active:
        regular_user.qualification = Qualification.ACTIVE
        db.add(
            ProjectMember(
                user_id=regular_user.id,
                project_id=project.id,
                role=MemberRole.MEMBER,
                position="기존",
            )
        )
    db.commit()
    base = f"{ROOT}/{period.id}"
    headers = auth(regular_token)
    admin = auth(admin_token)
    name = client.put(base + "/me/depositor", headers=headers).json()["data"][
        "depositor_name"
    ]
    body = dict(
        wants_kakao_invite=True,
        depositor_name=name,
        payment_checked=True,
        projects=[dict(project_id=project.id, position="새 역할")],
    )
    assert client.put(base + "/me", headers=headers, json=body).status_code == 200
    assert client.get(base + "/payments", headers=headers).status_code == 403
    uid = client.get(base + "/payments", headers=admin).json()["data"][0]["user_id"]
    assert (
        client.post(
            base + "/confirm", headers=admin, json={"user_ids": [uid, 99999999]}
        ).status_code
        == 403
    )
    assert db.query(SemesterRegistration).one().payment_confirmed_at is None
    assert (
        client.post(
            base + "/confirm", headers=admin, json={"user_ids": [uid]}
        ).status_code
        == 200
    )
    assert db.query(ProjectMember).one().position == "새 역할"
    assert client.delete(base + f"/confirm/{uid}", headers=admin).status_code == 200
    assert db.query(SemesterRegistration).one().status.value == "pending"
    member = db.query(ProjectMember).one()
    if was_active:
        assert member.position == "기존" and member.left_at is None
        assert regular_user.qualification == Qualification.ACTIVE
    else:
        assert member.left_at is not None
        assert regular_user.qualification == Qualification.REGULAR
