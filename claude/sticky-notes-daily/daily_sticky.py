#!/usr/bin/env python3
"""
Windows 스티커 메모 일일 자동 갱신 도구.

매일 실행되면:
  1) 스티커 메모 앱을 종료한다 (DB 안전 수정을 위해).
  2) 직전에 만든 "관리 메모"를 읽어, 취소선 처리된 항목은 버리고 나머지만 이월한다.
  3) 오늘 날짜 + D-day 카운터 + 이월된 할 일로 새 메모를 만든다.
  4) 새 메모의 Id를 state.json에 저장한다.
  5) 스티커 메모 앱을 다시 켠다.

설정은 config.json 에서 읽는다. (db_path/parent_id 는 비우면 자동 감지)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
STATE_PATH = HERE / "state.json"
BACKUP_DIR = HERE / "backups"
LOG_PATH = HERE / "run.log"

# 네이티브 Windows에서 실행 중인가? (WSL/Linux면 False)
IS_WINDOWS = os.name == "nt"

# .NET DateTime.Ticks 기준점 (0001-01-01 UTC), 1 tick = 100ns
DOTNET_EPOCH = dt.datetime(1, 1, 1, tzinfo=dt.timezone.utc)

# 스티커 메모 Text 컬럼의 줄 구분자
LINE_SEP = "\n"

# 취소선(strikethrough) 토큰 (실제 DB 확인 완료: \strike ... \strike0)
DEFAULT_STRIKE_TOKEN = r"\strike"

WEEKDAYS_KO = ["월", "화", "수", "목", "금", "토", "일"]


def to_native_path(p: str) -> str:
    """실행 환경에 맞게 경로를 변환한다.
    - 네이티브 Windows에서 '/mnt/c/...' -> 'C:\\...'
    - WSL/Linux에서 'C:\\...' -> '/mnt/c/...'
    그 외(이미 맞는 형식)는 그대로 둔다.
    """
    if IS_WINDOWS and p.startswith("/mnt/") and len(p) > 6:
        parts = p.split("/")  # ['', 'mnt', 'c', 'Users', ...]
        drive = parts[2].upper()
        rest = "\\".join(parts[3:])
        return f"{drive}:\\{rest}"
    if not IS_WINDOWS and len(p) >= 2 and p[1] == ":":
        drive = p[0].lower()
        rest = p[2:].replace("\\", "/").lstrip("/")
        return f"/mnt/{drive}/{rest}"
    return p


_STICKY_REL = Path("Packages") / "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe" / "LocalState" / "plum.sqlite"


def default_db_path() -> str | None:
    """config 에 db_path 가 없을 때 스티커 메모 DB 위치를 자동 탐색한다."""
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA")
        return str(Path(base) / _STICKY_REL) if base else None
    # WSL: 사용자명을 모르므로 /mnt/c/Users/*/AppData/Local/... 를 글롭으로 탐색
    import glob

    hits = glob.glob(f"/mnt/c/Users/*/AppData/Local/{_STICKY_REL.as_posix()}")
    return hits[0] if hits else None


def log(msg: str) -> None:
    line = f"[{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    # 콘솔 출력: pythonw(stdout=None)나 코드페이지 인코딩 오류에도 죽지 않게 방어.
    try:
        print(line, flush=True)
    except (OSError, ValueError, AttributeError):
        pass
    # 창 없는 스케줄 실행에서도 기록이 남도록 파일에도 UTF-8로 적는다.
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_json(path: Path, default: dict) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return dict(default)


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def now_ticks() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    return int((now - DOTNET_EPOCH).total_seconds() * 10_000_000)


# --------------------------------------------------------------------------- #
# 앱 제어 (네이티브 Windows 또는 WSL -> Windows)
# --------------------------------------------------------------------------- #
_TASKKILL = "taskkill" if IS_WINDOWS else "/mnt/c/Windows/System32/taskkill.exe"
_CMD = "cmd" if IS_WINDOWS else "/mnt/c/Windows/System32/cmd.exe"
_STICKY_APPID = "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App"


def kill_app() -> None:
    log("스티커 메모 앱 종료 시도...")
    subprocess.run(
        [_TASKKILL, "/IM", "Microsoft.Notes.exe", "/F"],
        capture_output=True,
    )
    time.sleep(2)


def start_app() -> None:
    log("스티커 메모 앱 재시작...")
    subprocess.run(
        [_CMD, "/c", "start", "", f"shell:AppsFolder\\{_STICKY_APPID}"],
        capture_output=True,
    )


# --------------------------------------------------------------------------- #
# 메모 텍스트 파싱/생성
# --------------------------------------------------------------------------- #
_ID_RE = re.compile(r"^\\id=[0-9a-fA-F-]+ ?(.*)$", re.DOTALL)


def strip_id(line: str) -> str:
    """줄 앞의 \\id=<guid> 접두사를 제거하고 본문만 반환."""
    m = _ID_RE.match(line)
    return m.group(1) if m else line


def make_line(content: str) -> str:
    """본문 content 를 새 \\id=<guid> 가 붙은 한 줄로 만든다."""
    return f"\\id={uuid.uuid4()} {content}"


def is_struck(content: str, strike_token: str) -> bool:
    return strike_token in content


# @MM-DD / @YYYY-MM-DD  (사용자가 적는 목표 날짜 마커 — 우선)
_AT_DATE_RE = re.compile(r"@\s*(?:(\d{4})[-./])?(\d{1,2})[-./](\d{1,2})")
# 도구가 정규화해 줄 끝에 붙인 형태:  (MM-DD) D-1 / (YYYY-MM-DD) D-DAY
_TAIL_DATE_RE = re.compile(
    r"\(\s*(?:(\d{4})[-./])?(\d{1,2})[-./](\d{1,2})\s*\)\s*D[-+]\S*(?:\s*\(지남\))?\s*$"
)


def _resolve_date(year, month, day, today: dt.date) -> dt.date:
    """연도가 생략되면, 7일 이상 지난 날짜는 내년으로 보고 그 외엔 올해로 본다."""
    if year:
        return dt.date(int(year), int(month), int(day))
    cand = dt.date(today.year, int(month), int(day))
    if (cand - today).days < -7:
        cand = dt.date(today.year + 1, int(month), int(day))
    return cand


def format_dtag(delta: int) -> str:
    if delta > 0:
        return f"D-{delta}"
    if delta == 0:
        return "D-DAY"
    return f"D+{-delta} (지남)"


def process_dday_line(content: str, today: dt.date) -> str:
    """
    D-DAY 구역의 한 줄을 받아, @날짜 또는 (날짜) 꼬리표를 읽어 D-N을 다시 계산한다.
    날짜 마커가 없으면 줄을 그대로 둔다(임의 메모 보존).
    예) '이벤트 @06-12'  -> '이벤트 (06-12) D-1'
        '이벤트 (06-12) D-1' -> 다음 날 '이벤트 (06-12) D-DAY'
    """
    m = _AT_DATE_RE.search(content)
    if m:
        name = content[: m.start()] + content[m.end():]
        name = _TAIL_DATE_RE.sub("", name)  # 기존 꼬리표 제거
    else:
        m = _TAIL_DATE_RE.search(content)
        if not m:
            return content.strip()  # 날짜 없음 -> 그대로 유지
        name = content[: m.start()]
    name = re.sub(r"\s{2,}", " ", name).strip()
    target = _resolve_date(m.group(1), m.group(2), m.group(3), today)
    delta = (target - today).days
    tail = f"({target.strftime('%m-%d')}) {format_dtag(delta)}"
    return f"{name} {tail}".strip()


def extract_sections(
    prev_text: str, dday_key: str, todo_key: str, strike_token: str, today: dt.date
) -> tuple[list[str], list[str]]:
    """
    직전 메모를 헤더 / D-DAY / 할 일 세 구역으로 나눠,
    취소선·빈 줄을 제외하고 D-DAY는 재계산, 할 일은 본문 그대로 이월한다.
    """
    lines = prev_text.split(LINE_SEP)
    region = "header"  # header -> dday -> todo
    dday: list[str] = []
    todo: list[str] = []
    for raw in lines:
        content = strip_id(raw)
        if region == "header" and dday_key in content:
            region = "dday"
            continue
        if region in ("header", "dday") and todo_key in content:
            region = "todo"
            continue
        if region == "dday":
            if is_struck(content, strike_token) or content.strip() == "":
                continue
            dday.append(process_dday_line(content, today))
        elif region == "todo":
            if is_struck(content, strike_token) or content.strip() == "":
                continue
            todo.append(content.strip())
    return dday, todo


def build_note_text(cfg: dict, dday_lines: list[str], todo_lines: list[str]) -> str:
    today = dt.date.today()
    wd = WEEKDAYS_KO[today.weekday()]
    date_str = f"{today.strftime('%Y-%m-%d')} ({wd})"

    lines: list[str] = []
    # 날짜 헤더 (볼드)
    lines.append(make_line(f"\\b {date_str}\\b0 "))

    # D-DAY 구역 (메모에서 이월 + 재계산)
    lines.append(make_line(f"\\b {cfg.get('dday_header', '── D-DAY ──')}\\b0 "))
    for d in dday_lines:
        lines.append(make_line(d))

    # 할 일 구역
    lines.append(make_line(f"\\b {cfg.get('todo_header', '── 할 일 ──')}\\b0 "))
    if todo_lines:
        for t in todo_lines:
            lines.append(make_line(t))
    else:
        lines.append(make_line(""))  # 빈 상태면 입력용 빈 줄 하나

    return LINE_SEP.join(lines)


# --------------------------------------------------------------------------- #
# DB 작업
# --------------------------------------------------------------------------- #
def backup_db(db_path: Path) -> None:
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    for suffix in ("", "-wal", "-shm"):
        src = Path(str(db_path) + suffix)
        if src.exists():
            shutil.copy2(src, BACKUP_DIR / f"{src.name}.{stamp}.bak")
    # 오래된 백업 정리 (최근 30개 세트만 유지)
    backups = sorted(BACKUP_DIR.glob("plum.sqlite.*.bak"))
    for old in backups[:-30]:
        old.unlink(missing_ok=True)
    log(f"DB 백업 완료 -> {BACKUP_DIR}")


def _read_copy(db_path: Path, sql: str, params: tuple):
    """앱이 DB를 잡고 있어도(/mnt/c + WAL) 읽기가 'disk I/O error'로 실패하지 않도록
    임시 복사본에서 쿼리한다."""
    import tempfile

    tmpdir = Path(tempfile.mkdtemp(prefix="sticky_"))
    try:
        local = tmpdir / "plum.sqlite"
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(db_path) + suffix)
            if src.exists():
                shutil.copy2(src, str(local) + suffix)
        con = sqlite3.connect(str(local))
        try:
            return con.execute(sql, params).fetchone()
        finally:
            con.close()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def fetch_note_text(db_path: Path, note_id: str) -> str | None:
    row = _read_copy(db_path, "SELECT Text FROM Note WHERE Id=?", (note_id,))
    return row[0] if row else None


def detect_parent_id(db_path: Path) -> str | None:
    """기존 메모의 ParentId(메모 컨테이너 GUID)를 자동 감지한다.
    모든 메모가 같은 ParentId를 공유하므로 아무 메모에서나 읽으면 된다.
    config.json 에 parent_id 를 적지 않아도 되도록 하기 위함."""
    row = _read_copy(
        db_path, "SELECT ParentId FROM Note WHERE ParentId IS NOT NULL LIMIT ?", (1,)
    )
    return row[0] if row else None


def insert_note(db_path: Path, cfg: dict, text: str, parent_id: str) -> str:
    new_id = str(uuid.uuid4())
    ticks = now_ticks()
    con = sqlite3.connect(str(db_path))
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute(
            """
            INSERT INTO Note
              (Text, WindowPosition, IsOpen, IsAlwaysOnTop, CreationNoteIdAnchor,
               Theme, IsFutureNote, RemoteId, ChangeKey, LastServerVersion,
               RemoteSchemaVersion, IsRemoteDataInvalid, PendingInsightsScan,
               Type, Id, ParentId, CreatedAt, DeletedAt, UpdatedAt)
            VALUES
              (?, NULL, 1, 0, NULL,
               ?, 0, NULL, NULL, NULL,
               NULL, 0, 0,
               NULL, ?, ?, ?, NULL, ?)
            """,
            (text, cfg.get("theme", "Yellow"), new_id, parent_id, ticks, ticks),
        )
        con.commit()
    finally:
        con.close()
    return new_id


# --------------------------------------------------------------------------- #
# 메인
# --------------------------------------------------------------------------- #
def run(cfg: dict, state: dict, *, dry_run: bool, manage_app: bool, force: bool) -> None:
    raw_db = (cfg.get("db_path") or "").strip()
    db_path = Path(to_native_path(raw_db)) if raw_db else None
    if db_path is None or not db_path.exists():
        auto = default_db_path()
        if auto and Path(auto).exists():
            db_path = Path(auto)
            log(f"DB 경로 자동 감지: {db_path}")
        else:
            log(f"!! DB 경로를 찾을 수 없습니다. config.json의 db_path를 설정하세요. "
                f"(설정값: {raw_db or '(없음)'} / 자동탐색: {auto or '실패'})")
            sys.exit(1)

    strike_token = cfg.get("strike_token", DEFAULT_STRIKE_TOKEN)
    todo_marker_key = cfg.get("todo_marker_key", "할 일")
    dday_marker_key = cfg.get("dday_marker_key", "D-DAY")
    today = dt.date.today()

    prev_id = state.get("managed_note_id")
    dday_lines: list[str] = []
    todo_lines: list[str] = []
    if prev_id:
        prev_text = fetch_note_text(db_path, prev_id)
        if prev_text is None:
            log(f"이전 관리 메모({prev_id})를 찾지 못함. 빈 메모로 시작.")
        else:
            dday_lines, todo_lines = extract_sections(
                prev_text, dday_marker_key, todo_marker_key, strike_token, today
            )
            log(f"이월: D-DAY {len(dday_lines)}건 / 할 일 {len(todo_lines)}건 (취소선 제외).")
    else:
        log("이전 관리 메모 없음 (첫 실행).")

    new_text = build_note_text(cfg, dday_lines, todo_lines)

    log("---- 생성될 메모 미리보기 ----")
    for ln in new_text.split(LINE_SEP):
        log("   " + strip_id(ln))
    log("------------------------------")

    if dry_run:
        log("[dry-run] DB를 수정하지 않고 종료합니다.")
        return

    # 하루 한 번만 생성: 오늘 날짜 메모가 이미 있으면 건너뜀
    # (스케줄러가 하루 여러 번 실행되거나, PC를 두 번 켜도 중복 메모가 안 생김)
    if not force and state.get("managed_note_date") == today.isoformat():
        log("오늘 날짜 메모가 이미 생성되어 있어 건너뜁니다. (강제 생성: --force)")
        return

    # parent_id: config 에 없거나 플레이스홀더면 DB에서 자동 감지
    parent_id = (cfg.get("parent_id") or "").strip()
    if not parent_id or parent_id.startswith("<"):
        parent_id = detect_parent_id(db_path) or ""
        if not parent_id:
            log("!! parent_id 자동 감지 실패. 기존 스티커 메모가 하나도 없으면"
                " 메모를 하나 만든 뒤 다시 실행하거나 config.json에 직접 설정하세요.")
            sys.exit(1)
        log(f"parent_id 자동 감지: {parent_id}")

    if manage_app:
        kill_app()

    backup_db(db_path)
    new_id = insert_note(db_path, cfg, new_text, parent_id)
    log(f"새 메모 생성 완료: {new_id}")

    state["managed_note_id"] = new_id
    state["managed_note_date"] = today.isoformat()
    state["last_run"] = dt.datetime.now().isoformat()
    save_json(STATE_PATH, state)

    if manage_app:
        start_app()


def main() -> None:
    ap = argparse.ArgumentParser(description="Windows 스티커 메모 일일 갱신")
    ap.add_argument("--dry-run", action="store_true", help="DB 수정 없이 미리보기만")
    ap.add_argument("--no-app", action="store_true", help="앱 종료/재시작을 하지 않음")
    ap.add_argument("--force", action="store_true", help="오늘 메모가 이미 있어도 강제로 새로 생성")
    args = ap.parse_args()

    cfg = load_json(CONFIG_PATH, {})
    if not cfg:
        log(f"!! 설정 파일이 없습니다: {CONFIG_PATH}")
        sys.exit(1)
    state = load_json(STATE_PATH, {})

    run(cfg, state, dry_run=args.dry_run, manage_app=not args.no_app, force=args.force)


if __name__ == "__main__":
    main()
