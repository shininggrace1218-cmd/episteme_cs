"""공통 도구: 시간, 해시, 식별자, 경로."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[2]


class EpistemeError(Exception):
    """사용자에게 그대로 보여줄 수 있는 오류. hint에는 해결 방법을 적는다."""

    def __init__(self, message: str, hint: str = "", details=None):
        super().__init__(message)
        self.message, self.hint, self.details = message, hint, details or []


def now_iso(tz: str = "Asia/Seoul") -> str:
    return datetime.now(ZoneInfo(tz)).isoformat(timespec="seconds")


def parse_time(value) -> datetime:
    """ISO 8601 날짜 또는 시각을 timezone이 있는 datetime으로. 시간대가 없으면 UTC로 본다."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        text = str(value).strip()
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def end_of_day(value, tz: str = "Asia/Seoul") -> datetime:
    """'2026-01-31'처럼 날짜만 주면 그날 끝까지 포함한다."""
    if isinstance(value, datetime):
        return parse_time(value)
    text = str(value)
    if len(text) == 10:
        d = date.fromisoformat(text)
        return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=ZoneInfo(tz))
    return parse_time(text)


def day(value) -> str:
    return str(value)[:10] if value else ""


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(obj) -> str:
    if isinstance(obj, bytes):
        data = obj
    elif isinstance(obj, str):
        data = obj.encode("utf-8")
    else:
        data = canonical(obj).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def make_id(prefix: str, *parts) -> str:
    """같은 입력이면 같은 ID가 나온다. 재수입 시 중복을 막는 근거가 된다."""
    return f"{prefix}-{sha('|'.join(str(p) for p in parts))[:12]}"


def norm(text) -> str:
    """이름 비교용 정규화: 전각/대소문자/공백/기호 차이를 없앤다."""
    t = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return re.sub(r"[^\w+#]", "", t).replace("_", "")


def slugify(text: str, fallback: str = "") -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60].strip("-")
    return t or f"x{sha(str(text) + fallback)[:8]}"


def filename(text: str) -> str:
    """Windows와 Obsidian 링크에서 모두 안전한 파일 이름."""
    t = unicodedata.normalize("NFC", str(text))
    t = re.sub(r'[\\/:*?"<>|#^\[\]\x00-\x1f]', " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")[:90].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", t or "x"):
        t += "_"
    return t or "untitled"


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
