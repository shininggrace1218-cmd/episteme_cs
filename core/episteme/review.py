"""복습 우선순위. 이해도와 망각 가능성을 섞지 않고 각각 근거로 보여준다."""
from __future__ import annotations

from datetime import datetime, timezone

from .mastery import forgetting_risk
from .util import norm, parse_time

KINDS = {"recall": "암기", "explain": "설명", "apply": "적용", "transfer": "전이"}
WEIGHTS = {"forgetting": 0.40, "low_confidence": 0.25, "prerequisite": 0.20, "goal": 0.15}


def last_review(state, cid):
    rows = [e for e in state.events_of(cid) if e["event_type"] == "review" and e.get("outcome")]
    return max(rows, key=lambda e: parse_time(e["occurred_at"]))["outcome"] if rows else None


def queue(state, now: datetime | None = None, limit: int | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    goals = {norm(g) for g in state.config.get("goals", [])}
    items = state.profile().get("goals")
    goals |= {norm(g["value"]) for g in items} if isinstance(items, list) else set()
    out = []
    for cid, note in state.notes.items():
        s = state.summary(cid, now=now)
        if not s["last_verified"]:
            continue
        risk = forgetting_risk(s["last_verified"], s["level"], now) or 0
        dep = min(1.0, len(state.dependents(cid)) / 4)
        names = {norm(state.title(cid)), norm(note.meta.get("title_en")), norm(note.meta.get("domain"))}
        goal = 1.0 if any(g and any(g in n or n in g for n in names if n) for g in goals) else 0.0
        parts = {"forgetting": risk, "low_confidence": 1 - (s["confidence"] or 0), "prerequisite": dep, "goal": goal}
        score = sum(WEIGHTS[k] * v for k, v in parts.items())
        outcome = last_review(state, cid)
        if outcome in ("fail", "partial") or s["active_misconception"]:
            score += 0.2
        due = parse_time(s["review_due"]) <= now
        why = []
        if s["active_misconception"]:
            why.append("교정되지 않은 오개념")
        if outcome == "fail":
            why.append("최근 복습 실패")
        if due:
            why.append("복습 예정일 지남")
        if (s["confidence"] or 0) < 0.5:
            why.append("평가 신뢰도 낮음")
        if dep >= 0.5:
            why.append("여러 개념의 선수 지식")
        out.append({"concept_id": cid, "title": state.title(cid), "level": s["level"], "score": s["score"], "confidence": s["confidence"],
                    "forgetting_risk": risk, "due": s["review_due"], "is_due": due, "priority": round(min(1.0, score), 3), "parts": parts,
                    "reasons": why, "tasks": [t for t in state.review_tasks.values() if t["concept_id"] == cid and t.get("status", "open") == "open"]})
    out.sort(key=lambda r: (not r["is_due"], -r["priority"], r["concept_id"]))
    return out[:limit] if limit else out


def next_learning(state, limit: int = 8) -> list[dict]:
    """미확인 개념 중 선수 지식이 준비된 것부터 제안한다."""
    depths, out = state.depths(), []
    for cid in state.notes:
        s = state.summary(cid)
        if s["level"] not in ("U", "L0"):
            continue
        pre = state.prerequisites(cid)
        ready = [p for p in pre if state.summary(p)["level"] not in ("U", "L0")]
        out.append({"concept_id": cid, "title": state.title(cid), "level": s["level"], "missing": [state.title(p) for p in pre if p not in ready],
                    "ready_ratio": len(ready) / len(pre) if pre else 0.5, "depth": depths[cid], "unlocks": len(state.dependents(cid))})
    out.sort(key=lambda r: (-r["ready_ratio"], r["depth"], -r["unlocks"], r["concept_id"]))
    return out[:limit]
