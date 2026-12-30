# 정회원 학기 등록 API

[활동회원 등록 일원화](https://app.notion.com/p/41a70e37e9c780f19ba3d802d1bfc4e1), [34차 회의록](https://app.notion.com/p/34-43970e37e9c78092b992f4d3c5e288c0), [35차 회의록](https://app.notion.com/p/5b2df97f025782449d7401101b9e76f1)을 기준으로 한다.

기본 경로는 `/semester-registrations`다. 날짜는 한국 시간으로 계산하며 시작일과 마감일을 포함한다. 정회원과 활동회원 모두 신청할 수 있다. 등록 대상 스냅샷은 미등록 집계용으로만 쓴다.

## 회원 화면

1. `GET /current`의 `data`가 null이면 진행 중인 등록이 없다. 있으면 `period_id`를 아래 경로의 `{id}`에 사용한다. 프로필은 기존 `GET /users/me`로 채우고 학과와 학적 상태를 확인한 뒤 변경된 값은 `PATCH /users/me`로 저장한다. 프로젝트는 `available_projects` 중에서 복수 선택할 수 있다.
2. `signature_required`가 참이고 `has_signature`가 거짓이면 `PUT /{id}/me/signature`에 multipart 필드 `file`로 PNG를 올린다. 최대 2 MiB, 400만 픽셀이다. 서명은 회원별 하나로 다음 학기에도 재사용하며 다시 올리면 교체한다.
3. `exemption_reason`이 없으면 송금 **전에** `PUT /{id}/me/depositor`로 입금자명을 예약한다. 반환된 `depositor_name`, `bank_account`, `fee_amount`를 보여준다. 이름이 겹치면 1부터 9까지 붙인다. 면제자는 송금 단계를 건너뛴다.
4. `PUT /{id}/me`로 제출한다. 다음은 일반 회원의 요청 예시다.

```json
{
  "wants_kakao_invite": true,
  "projects": [{"project_id": 12, "position": "서버"}],
  "payment_checked": true,
  "depositor_name": "홍길동1"
}
```

`status`는 미제출이면 null, 입금 확인 대기는 `pending`, 확정은 `confirmed`다. 면제자는 즉시 확정된다. 확정 시 활동회원 자격과 프로젝트 소속을 반영한다. 기존 리더 권한을 유지하며 운영팀은 선택할 수 없다.

마감 전에는 같은 PUT으로 수정한다. 프로젝트 목록은 전체를 보내며 빈 배열은 선택 해제를 뜻한다. 입금자명과 입금 상태는 회원이 바꿀 수 없다. 마감 후에도 `GET /{id}/me`로 확인할 수 있다. 누적 활동 이력은 기존 `GET /users/me/activities`에서 조회한다.

## 운영팀

- `POST /periods`에 학기 설정을 보내면 기간 ID를 반환한다. 프로젝트를 지정하지 않으면 선택 가능한 프로젝트가 없다.

```json
{
  "semester": "2027-1",
  "start_date": "2027-02-20",
  "end_date": "2027-03-07",
  "fee_amount": 30000,
  "bank_account": "은행 계좌번호 예금주",
  "collect_signature": true,
  "exempt_designer": true,
  "project_ids": [12, 15]
}
```

- `GET /{id}/payments`에서 제출자와 입금자명, 면제 사유, 잡담방 초대 희망 여부를 조회한다.
- `POST /{id}/confirm`에 `{"user_ids":[1,2]}`를 보낸다. 한 번에 최대 200명이며 한 건이라도 실패하면 모두 취소한다.
- `DELETE /{id}/confirm/{user_id}`는 입금 확인 한 건을 대기로 되돌린다. 이 신청으로 생긴 소속은 종료하고 기존 소속의 포지션은 복원한다. 이후 다른 사람이 역할이나 포지션을 바꿨다면 충돌이 발생할 수 있다. 다음 학기 등록이 시작되면 이전 학기의 입금 상태를 바꿀 수 없다.

## 배포

Alembic 리비전 `e87c4d21ab93`까지 적용한다. 서명 수집 시 기존 OCI 설정에 더해 `OCI_MEMBER_SIGNATURE_BUCKET`에 공개 읽기를 차단한 별도 버킷 이름을 지정하고 서비스 계정에 업로드와 삭제 권한을 부여한다. API는 회원 서명의 URL과 객체 키를 반환하지 않는다.
