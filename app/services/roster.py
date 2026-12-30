from __future__ import annotations

import csv
import io
import re
import zipfile
from typing import Iterator, NamedTuple, Sequence
from xml.etree.ElementTree import ParseError

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.exceptions import EmptyRosterError, InvalidRosterFileError, RosterTooLargeError
from app.models import GraduationStatus, MemberRole, MemberTrack
from app.utils.text import normalize_text

MAX_ROWS = 2000
MAX_ROSTER_FILE_BYTES = 5 * 1024 * 1024
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_CONTENT_TYPE = "text/csv"
_MAX_NAME = 100
_MAX_EMAIL = 255
_MAX_STUDENT_ID = 50
_MAX_POSITION = 50
_MAX_GENERATION = 20  # matches users.generation column length

# Header aliases (normalized: lowercased, non-alphanumeric/non-Hangul stripped).
_NAME_HEADERS = {"이름", "성명", "성함", "name"}
_STUDENT_ID_HEADERS = {"학번", "studentid", "sid", "학번sid"}
_GENERATION_HEADERS = {"기수", "generation"}
_GRADUATION_STATUS_HEADERS = {"재학여부", "학적상태", "graduationstatus"}
_GRADUATION_STATUS_BY_LABEL = {status.value: status for status in GraduationStatus}
_TRACK_HEADERS = {"직군", "구분", "track"}
_TRACK_BY_LABEL = {
    "프로그래머": MemberTrack.PROGRAMMER,
    "개발자": MemberTrack.PROGRAMMER,
    "programmer": MemberTrack.PROGRAMMER,
    "디자이너": MemberTrack.DESIGNER,
    "designer": MemberTrack.DESIGNER,
}

PROJECT_MEMBER_HEADERS = ("이름", "이메일", "학번", "역할", "포지션")
_PROJECT_MEMBER_ROLES = {"팀장": MemberRole.LEADER, "팀원": MemberRole.MEMBER}

MULTI_PROJECT_MEMBER_HEADERS = (
    "프로젝트명",
    "프로젝트원 이름",
    "학번",
    "역할",
    "포지션",
)


class ProjectMemberRosterRow(NamedTuple):
    row_number: int
    name: str
    email: str
    student_id: str
    role: MemberRole
    position: str | None


class MultiProjectMemberRosterRow(NamedTuple):
    row_number: int
    project_name: str
    name: str
    student_id: str
    role: MemberRole
    position: str | None


def _norm_header(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"[^0-9a-z가-힣]", "", str(value).strip().lower())


def _cell_to_str(value: object) -> str:
    """Render a cell as a trimmed string (int/float ids -> digits, not '2021.0')."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _xlsx_rows(content: bytes) -> Iterator[Sequence[object]]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (
        InvalidFileException,
        zipfile.BadZipFile,
        KeyError,
        OSError,
        ValueError,
        ParseError,
    ):
        raise InvalidRosterFileError()
    try:
        yield from workbook.active.iter_rows(values_only=True)
    finally:
        workbook.close()


def _csv_rows(content: bytes) -> Iterator[Sequence[object]]:
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            text = None
    if text is None:
        raise InvalidRosterFileError()
    yield from csv.reader(io.StringIO(text))


def parse_member_roster(
    content: bytes,
    filename: str,
) -> tuple[list[tuple[str, str]], list[tuple[str, str, str]]]:
    """
    Parse an .xlsx or .csv member roster into (valid_rows, invalid_rows).

    The file type is chosen by the filename extension (.xlsx or .csv); any other
    extension is rejected. The first row is the header; the name and student_id
    columns are located by header text (case-insensitive, Korean/English aliases,
    column order agnostic):
      - name:       이름 / 성명 / name
      - student_id: 학번 / student_id / sid

    Returns:
      valid_rows:   list of (name, student_id), normalized.
      invalid_rows: list of (name, student_id, reason) for rows missing a field —
                    reason is "missing_name", "missing_student_id", or "invalid"
                    (over-length). Skipped, not fatal.

    Raises:
      InvalidRosterFileError (400): unsupported extension, unreadable file, or
                                    missing name/student_id header.
      EmptyRosterError (422): header present but no data rows.
      RosterTooLargeError (400): more than MAX_ROWS data rows.
    """
    name = (filename or "").lower()
    if name.endswith(".csv"):
        rows = _csv_rows(content)
    elif name.endswith(".xlsx"):
        rows = _xlsx_rows(content)
    else:
        raise InvalidRosterFileError()

    try:
        header = next(rows)
    except StopIteration:
        raise EmptyRosterError()

    name_idx = student_id_idx = None
    for index, cell in enumerate(header or ()):
        key = _norm_header(cell)
        if name_idx is None and key in _NAME_HEADERS:
            name_idx = index
        if student_id_idx is None and key in _STUDENT_ID_HEADERS:
            student_id_idx = index

    if name_idx is None:
        raise InvalidRosterFileError("이름 헤더를 찾을 수 없습니다.")
    if student_id_idx is None:
        raise InvalidRosterFileError("학번 헤더를 찾을 수 없습니다.")

    valid: list[tuple[str, str]] = []
    invalid: list[tuple[str, str, str]] = []
    count = 0
    for row in rows:
        name = normalize_text(
            _cell_to_str(row[name_idx]) if name_idx < len(row) else ""
        )
        student_id = normalize_text(
            _cell_to_str(row[student_id_idx]) if student_id_idx < len(row) else ""
        )
        if not name and not student_id:
            continue  # fully-empty spacer row
        count += 1
        if count > MAX_ROWS:
            raise RosterTooLargeError()

        if not student_id:
            invalid.append((name, student_id, "missing_student_id"))
        elif not name:
            invalid.append((name, student_id, "missing_name"))
        elif len(name) > _MAX_NAME or len(student_id) > _MAX_STUDENT_ID:
            invalid.append((name, student_id, "invalid"))
        else:
            valid.append((name, student_id))

    if not valid and not invalid:
        raise EmptyRosterError()

    return valid, invalid


class ActiveMemberRosterRow(NamedTuple):
    row_number: int
    name: str
    student_id: str
    generation: str | None
    graduation_status: GraduationStatus | None
    track: MemberTrack | None = None


def parse_active_member_roster(
    content: bytes, filename: str
) -> tuple[list[ActiveMemberRosterRow], list[dict]]:
    """
    Parse an .xlsx or .csv 활동회원 명부 for the active-roster bulk update.

    이름/학번은 필수, 기수/학적상태/직군은 선택 컬럼이다: 헤더 자체가 없거나 특정
    행의 셀이 비어 있으면 그 필드는 `None`으로 남는다 (신규로 생성되는 임시
    회원에 "26"/"학부생" 같은 실제 값처럼 보이는 기본값을 채우지 않기 위함 --
    호출자가 결정하는 부분).

    Returns (valid_rows, row_errors) -- row_errors가 하나라도 있으면 호출자는
    전체 업로드를 거부해야 한다 (부분 반영 없음).

    Raises:
      InvalidRosterFileError (400): 지원하지 않는 확장자, 손상된 파일, 이름/학번
                                     헤더 누락.
      EmptyRosterError (422): 헤더만 있고 데이터 행이 없음.
      RosterTooLargeError (400): MAX_ROWS 초과.
    """
    name = (filename or "").lower()
    if name.endswith(".csv"):
        rows = _csv_rows(content)
    elif name.endswith(".xlsx"):
        rows = _xlsx_rows(content)
    else:
        raise InvalidRosterFileError()

    try:
        header = next(rows)
    except StopIteration:
        raise EmptyRosterError()

    indexes: dict[str, int] = {}
    for index, cell in enumerate(header or ()):
        indexes.setdefault(_norm_header(cell), index)

    name_idx = next((indexes[key] for key in indexes if key in _NAME_HEADERS), None)
    student_id_idx = next(
        (indexes[key] for key in indexes if key in _STUDENT_ID_HEADERS), None
    )
    generation_idx = next(
        (indexes[key] for key in indexes if key in _GENERATION_HEADERS), None
    )
    graduation_status_idx = next(
        (indexes[key] for key in indexes if key in _GRADUATION_STATUS_HEADERS), None
    )
    track_idx = next((indexes[key] for key in indexes if key in _TRACK_HEADERS), None)

    if name_idx is None:
        raise InvalidRosterFileError("이름 헤더를 찾을 수 없습니다.")
    if student_id_idx is None:
        raise InvalidRosterFileError("학번 헤더를 찾을 수 없습니다.")

    def _cell(row: Sequence[object], idx: int | None) -> str:
        if idx is None or idx >= len(row):
            return ""
        return normalize_text(_cell_to_str(row[idx]))

    valid: list[ActiveMemberRosterRow] = []
    errors: list[dict] = []
    count = 0
    for row in rows:
        row_name = _cell(row, name_idx)
        student_id = _cell(row, student_id_idx)
        generation_cell = _cell(row, generation_idx)
        graduation_status_cell = _cell(row, graduation_status_idx)
        track_cell = _cell(row, track_idx)

        if (
            not row_name
            and not student_id
            and not generation_cell
            and not graduation_status_cell
            and not track_cell
        ):
            continue  # fully-empty spacer row

        count += 1
        if count > MAX_ROWS:
            raise RosterTooLargeError()
        row_number = count

        if not student_id:
            errors.append(
                _project_member_error(
                    row_number,
                    "학번",
                    "missing_student_id",
                    f'"{row_name}"의 학번을 찾을 수 없습니다.',
                )
            )
            continue
        if not row_name:
            errors.append(
                _project_member_error(
                    row_number,
                    "이름",
                    "missing_name",
                    f'"{student_id}"의 이름을 찾을 수 없습니다.',
                )
            )
            continue
        if len(row_name) > _MAX_NAME or len(student_id) > _MAX_STUDENT_ID:
            errors.append(
                _project_member_error(
                    row_number,
                    "이름" if len(row_name) > _MAX_NAME else "학번",
                    "invalid",
                    f'"{row_name or student_id}"의 데이터 형식이 올바르지 않습니다.',
                )
            )
            continue
        if len(generation_cell) > _MAX_GENERATION:
            errors.append(
                _project_member_error(
                    row_number,
                    "기수",
                    "too_long",
                    f"기수는 {_MAX_GENERATION}자 이하여야 합니다.",
                )
            )
            continue

        graduation_status: GraduationStatus | None = None
        if graduation_status_cell:
            graduation_status = _GRADUATION_STATUS_BY_LABEL.get(graduation_status_cell)
            if graduation_status is None:
                errors.append(
                    _project_member_error(
                        row_number,
                        "학적상태",
                        "invalid_graduation_status",
                        "학적상태는 학부생/졸업생/휴학생/대학원생 중 하나여야 합니다.",
                    )
                )
                continue

        track: MemberTrack | None = None
        if track_cell:
            track = _TRACK_BY_LABEL.get(track_cell.lower())
            if track is None:
                errors.append(
                    _project_member_error(
                        row_number,
                        "직군",
                        "invalid_track",
                        "직군은 프로그래머/디자이너 중 하나여야 합니다.",
                    )
                )
                continue

        valid.append(
            ActiveMemberRosterRow(
                row_number,
                row_name,
                student_id,
                generation_cell or None,
                graduation_status,
                track,
            )
        )

    if not valid and not errors:
        raise EmptyRosterError()

    return valid, errors


def parse_project_member_roster(
    content: bytes, filename: str
) -> tuple[list[ProjectMemberRosterRow], list[dict]]:
    """Parse the fixed Korean project-member XLSX/CSV format."""
    name = (filename or "").lower()
    if name.endswith(".csv"):
        rows = _csv_rows(content)
    elif name.endswith(".xlsx"):
        rows = _xlsx_rows(content)
    else:
        return [], [
            _project_member_error(
                0,
                "file",
                "invalid_file",
                ".xlsx 또는 .csv 파일을 첨부해주세요.",
            )
        ]

    try:
        header = next(rows)
    except (InvalidRosterFileError, StopIteration):
        return [], [
            _project_member_error(0, "file", "invalid_file", "파일 양식이 올바르지 않습니다.")
        ]

    indexes = {_norm_header(cell): index for index, cell in enumerate(header or ())}
    errors = [
        _project_member_error(
            1, header_name, "missing_header", f"{header_name} 열을 찾을 수 없습니다."
        )
        for header_name in PROJECT_MEMBER_HEADERS
        if _norm_header(header_name) not in indexes
    ]
    if errors:
        return [], errors

    parsed: list[ProjectMemberRosterRow] = []
    count = 0
    for row_number, row in enumerate(rows, start=2):
        values = {
            header_name: normalize_text(
                _cell_to_str(row[indexes[_norm_header(header_name)]])
                if indexes[_norm_header(header_name)] < len(row)
                else ""
            )
            for header_name in PROJECT_MEMBER_HEADERS
        }
        if not any(values.values()):
            continue

        count += 1
        if count > MAX_ROWS:
            errors.append(
                _project_member_error(
                    row_number,
                    "file",
                    "too_many_rows",
                    f"명단은 최대 {MAX_ROWS}행까지 가능합니다.",
                )
            )
            break

        row_errors: list[dict] = []
        if not values["이름"]:
            row_errors.append(
                _project_member_error(row_number, "이름", "required", "이름을 입력해주세요.")
            )
        elif len(values["이름"]) > _MAX_NAME:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "이름",
                    "too_long",
                    f"이름은 {_MAX_NAME}자 이하여야 합니다.",
                )
            )

        if not values["이메일"] and not values["학번"]:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "이메일",
                    "missing_identifier",
                    "이메일 또는 학번을 입력해주세요.",
                )
            )
        if len(values["이메일"]) > _MAX_EMAIL:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "이메일",
                    "too_long",
                    f"이메일은 {_MAX_EMAIL}자 이하여야 합니다.",
                )
            )
        if len(values["학번"]) > _MAX_STUDENT_ID:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "학번",
                    "too_long",
                    f"학번은 {_MAX_STUDENT_ID}자 이하여야 합니다.",
                )
            )

        role = _PROJECT_MEMBER_ROLES.get(values["역할"])
        if role is None:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "역할",
                    "invalid_role",
                    "역할은 팀장 또는 팀원이어야 합니다.",
                )
            )
        if len(values["포지션"]) > _MAX_POSITION:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "포지션",
                    "too_long",
                    f"포지션은 {_MAX_POSITION}자 이하여야 합니다.",
                )
            )

        if row_errors:
            errors.extend(row_errors)
            continue
        parsed.append(
            ProjectMemberRosterRow(
                row_number,
                values["이름"],
                values["이메일"].lower(),
                values["학번"],
                role,
                values["포지션"] or None,
            )
        )

    if not parsed and not errors:
        errors.append(
            _project_member_error(2, "file", "empty_roster", "팀원 명단이 비어 있습니다.")
        )
    return parsed, errors


def parse_multi_project_member_roster(
    content: bytes, filename: str
) -> tuple[list[MultiProjectMemberRosterRow], list[dict]]:
    """
    Parse the fixed Korean multi-project member format
    (프로젝트명/프로젝트원 이름/학번/역할/포지션), used to bulk replace
    member rosters across several projects at once, routed by project name.

    Unlike parse_project_member_roster, this format is .xlsx only.
    """
    if not (filename or "").lower().endswith(".xlsx"):
        return [], [
            _project_member_error(0, "file", "invalid_file", ".xlsx 파일을 첨부해주세요.")
        ]

    try:
        rows = _xlsx_rows(content)
        header = next(rows)
    except (InvalidRosterFileError, StopIteration):
        return [], [
            _project_member_error(0, "file", "invalid_file", "파일 양식이 올바르지 않습니다.")
        ]

    indexes = {_norm_header(cell): index for index, cell in enumerate(header or ())}
    errors = [
        _project_member_error(
            1, header_name, "missing_header", f"{header_name} 열을 찾을 수 없습니다."
        )
        for header_name in MULTI_PROJECT_MEMBER_HEADERS
        if _norm_header(header_name) not in indexes
    ]
    if errors:
        return [], errors

    parsed: list[MultiProjectMemberRosterRow] = []
    for row_number, row in enumerate(rows, start=2):
        values = {
            header_name: normalize_text(
                _cell_to_str(row[indexes[_norm_header(header_name)]])
                if indexes[_norm_header(header_name)] < len(row)
                else ""
            )
            for header_name in MULTI_PROJECT_MEMBER_HEADERS
        }
        if not any(values.values()):
            continue

        row_errors: list[dict] = []
        if not values["프로젝트명"]:
            row_errors.append(
                _project_member_error(row_number, "프로젝트명", "required", "프로젝트명을 입력해주세요.")
            )
        elif values["프로젝트명"] == "운영팀":
            row_errors.append(
                _project_member_error(
                    row_number,
                    "프로젝트명",
                    "admin_team_not_allowed",
                    "운영팀은 팀원 소속 일괄 갱신 대상에 포함할 수 없습니다.",
                )
            )

        if not values["프로젝트원 이름"]:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "프로젝트원 이름",
                    "required",
                    "프로젝트원 이름을 입력해주세요.",
                )
            )

        if not values["학번"]:
            row_errors.append(
                _project_member_error(row_number, "학번", "required", "학번을 입력해주세요.")
            )

        role = _PROJECT_MEMBER_ROLES.get(values["역할"])
        if role is None:
            row_errors.append(
                _project_member_error(
                    row_number,
                    "역할",
                    "invalid_role",
                    "역할은 팀장 또는 팀원이어야 합니다.",
                )
            )

        if row_errors:
            errors.extend(row_errors)
            continue
        parsed.append(
            MultiProjectMemberRosterRow(
                row_number,
                values["프로젝트명"],
                values["프로젝트원 이름"],
                values["학번"],
                role,
                values["포지션"] or None,
            )
        )

    if not parsed and not errors:
        errors.append(
            _project_member_error(2, "file", "empty_roster", "팀원 명단이 비어 있습니다.")
        )
    return parsed, errors


def build_multi_project_member_template(members: Sequence[object]) -> bytes:
    """
    Build the editable multi-project workbook from active memberships across
    every project, keyed by project name for the bulk-by-name replace endpoint.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "팀원"
    sheet.append(MULTI_PROJECT_MEMBER_HEADERS)
    for member in sorted(
        members,
        key=lambda item: (
            item.project.name,
            item.role != MemberRole.LEADER,
            item.user.name,
            item.user_id,
        ),
    ):
        sheet.append(
            (
                member.project.name,
                member.user.name,
                member.user.student_id or "",
                "팀장" if member.role == MemberRole.LEADER else "팀원",
                member.position or "",
            )
        )
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def build_project_member_template(members: Sequence[object]) -> bytes:
    """Build the editable workbook from active memberships."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "팀원"
    sheet.append(PROJECT_MEMBER_HEADERS)
    for member in sorted(
        members,
        key=lambda item: (
            item.role != MemberRole.LEADER,
            item.user.name,
            item.user_id,
        ),
    ):
        sheet.append(
            (
                member.user.name,
                member.user.email or "",
                member.user.student_id or "",
                "팀장" if member.role == MemberRole.LEADER else "팀원",
                member.position or "",
            )
        )
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def _project_member_error(row: int, field: str, code: str, message: str) -> dict:
    return {"row": row, "field": field, "code": code, "message": message}
