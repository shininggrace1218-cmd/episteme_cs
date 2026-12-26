"""공개 전 자동 검사. 비밀 값과 민감 정보의 흔한 형태를 찾는다. 모든 기밀을 판별할 수는 없다."""
from __future__ import annotations

import re

RULES = [
    ("block", "비밀 키", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("block", "AWS 키", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("block", "GitHub 토큰", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("block", "API 키", re.compile(r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[0-9A-Za-z-]{10,})")),
    ("block", "JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("block", "비밀번호 값", re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|비밀번호)\s*[:=]\s*['\"]?[^\s'\"<>]{6,}")),
    ("block", "접속 문자열", re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp|ftp)://[^\s/:@]+:[^\s@]+@")),
    ("block", "주민등록번호 형식", re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[- ]?[1-8]\d{6}(?!\d)")),
    ("block", "카드번호 형식", re.compile(r"(?<!\d)(?:\d{4}[- ]){3}\d{4}(?!\d)")),
    ("block", "로컬 파일 경로", re.compile(r"(?i)(?:(?<![A-Za-z])[a-z]:\\(?:Users|Documents)[^\s\"'<>|]*|/(?:home|Users)/[a-z][\w.-]*/[^\s\"'<>)]*)")),
    ("block", "사내 공유 경로", re.compile(r"(?<!\\)\\\\[A-Za-z0-9][\w.-]+\\[\w$.-]+")),
    ("warn", "내부 IP 주소", re.compile(r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})(?![\d.])")),
    ("warn", "내부 주소", re.compile(r"(?i)\b(?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:corp|internal|intra|lan|local)\b")),
    ("warn", "이메일", re.compile(r"\b[\w.+-]+@[\w-]+\.[A-Za-z]{2,}(?:\.[A-Za-z]{2,})?\b")),
    ("warn", "전화번호", re.compile(r"(?<!\d)01[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)")),
    ("warn", "대외비 표시", re.compile(r"(?i)대외비|사내\s*한정|confidential|internal use only")),
]


def scan_text(text: str, where: str = "", terms=()) -> list[dict]:
    out = []
    for severity, rule, rx in RULES:
        for m in rx.finditer(text):
            s = m.group(0)
            out.append({"severity": severity, "rule": rule, "where": where, "line": text.count("\n", 0, m.start()) + 1, "excerpt": s[:4] + "…" + (s[-2:] if len(s) > 10 else "")})
    low = text.casefold()
    for t in terms:
        t = str(t).strip()
        if t and t.casefold() in low:
            i = low.index(t.casefold())
            out.append({"severity": "block", "rule": "직접 등록한 금지어", "where": where, "line": text.count("\n", 0, i) + 1, "excerpt": t[:1] + "…"})
    return out
