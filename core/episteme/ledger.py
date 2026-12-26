"""추가 전용 원장(JSONL). 각 줄은 앞줄까지의 해시를 이어 받아 수동 수정·삭제를 감지한다."""
from __future__ import annotations

import json

from .util import EpistemeError, canonical, now_iso, sha

NAMES = {
    "learning_events": "ledger/learning_events.jsonl",
    "evidence": "ledger/evidence.jsonl",
    "assessments": "ledger/assessments.jsonl",
    "edges": "ledger/edges.jsonl",
    "questions": "ledger/questions.jsonl",
    "review_tasks": "ledger/review_tasks.jsonl",
    "profile": "ledger/profile.jsonl",
    "competencies": "ledger/competencies.jsonl",
    "projects": "ledger/projects.jsonl",
    "sources": "ledger/sources.jsonl",
    "packages": "ledger/packages.jsonl",
    "approvals": "approvals/approvals.jsonl",
}


def _chain(prev: str, record: dict) -> str:
    return sha(prev + canonical(record))[:24]


def load(reader, name: str, verify: bool = False) -> list[dict]:
    text = reader.read_text(NAMES[name]) or ""
    out, prev = [], ""
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            raise EpistemeError(f"{NAMES[name]} {n}번째 줄이 손상되었습니다: {e.msg}", "백업에서 복원하세요: python -m episteme restore")
        chain = rec.pop("_chain", None)
        if verify and chain != _chain(prev, rec):
            raise EpistemeError(f"{NAMES[name]} {n}번째 줄이 기록 이후 수정되었습니다.", "원장은 직접 고치지 않습니다. 정정은 관리 화면에서 새 기록으로 남기고, 이 파일은 백업에서 복원하세요.")
        prev = chain or ""
        out.append(rec)
    return out


def append(tx, name: str, *records: dict):
    if not records:
        return
    rel = NAMES[name]
    text = tx.read_text(rel) or ""
    prev = ""
    if text.strip():
        prev = json.loads(text.rstrip("\n").rsplit("\n", 1)[-1]).get("_chain", "")
    lines = []
    for rec in records:
        rec = {k: v for k, v in rec.items() if k != "_chain"}
        rec.setdefault("recorded_at", now_iso(tx.tz))
        rec.setdefault("schema_version", "1.0")
        prev = _chain(prev, rec)
        lines.append(canonical({**rec, "_chain": prev}))
    tx.write(rel, text + "\n".join(lines) + "\n")
