"""성장 지표. 정의·분모·기간을 함께 돌려주고, 자료가 부족하면 값을 null로 둔다."""
from __future__ import annotations

from .mastery import is_independent, positive
from .util import end_of_day, parse_time

MIN_N = 3
DEFINITIONS = {
    "breadth": ("지식의 폭", "기간 끝 시점에 최소 coverage(35%) 이상으로 평가된 개념 수. 노트 수가 아니다."),
    "depth": ("지식의 깊이", "평가된 개념 중 근거로 확인된 단계가 L2 이상인 비율"),
    "connection": ("연결", "스스로 만든 개념 연결 사건 수. 자동으로 만든 링크 수는 세지 않는다."),
    "speed": ("학습 속도", "기간 중 확인 단계가 올라간 횟수를 30일 기준으로 환산한 값"),
    "retention": ("유지율", "결과가 기록된 복습 중 통과한 비율"),
    "transfer": ("전이", "다른 맥락에 스스로 적용한 긍정적 근거의 수"),
    "self_correction": ("자기 교정", "발견된 오개념 중 AI의 큰 도움 없이 스스로 교정한 비율"),
    "independence": ("지적 독립성", "평가에 쓰인 근거 중 독립 수행(도움 없음 또는 힌트만)의 비율"),
}
ORDER = ["U", "L0", "L1", "L2", "L3", "L4", "L5"]


def _within(row, start, end, key="occurred_at"):
    t = parse_time(row[key])
    return (start is None or t >= start) and (end is None or t <= end)


def metrics(state, start=None, end=None, domain: str | None = None) -> dict:
    lo = parse_time(start) if start else None
    hi = end_of_day(end, state.tz) if end else None
    ids = [c for c, n in state.notes.items() if not domain or n.meta.get("domain") == domain]
    idset = set(ids)
    events = [e for e in state.events if _within(e, lo, hi) and (not domain or idset & set(e.get("concept_ids", [])))]
    sums = {c: state.summary(c, as_of=hi) for c in ids}
    assessed = [s for s in sums.values() if s["coverage"] >= state.rubric["min_coverage"]]
    used = {i for c in ids for a in state.assessments_of(c) if a.get("record") != "status" and _within(a, lo, hi, "assessed_at")
            for i in [*(a.get("evidence_ids") or []), *(x for d in (a.get("dimensions") or {}).values() if d for x in d.get("evidence_ids") or [])]}
    evs = [state.evidence[i] for i in used if i in state.evidence]
    ups, dates = 0, []
    for s in sums.values():
        prev = "U"
        for p in s["points"]:
            t = parse_time(p["assessed_at"])
            if (lo is None or t >= lo) and ORDER.index(p["level"]) > ORDER.index(prev):
                ups += 1
            if lo is None or t >= lo:
                dates.append(t)
            prev = p["level"]
    if lo and hi:
        span = (hi - lo).total_seconds() / 86400
    elif dates:
        span = ((hi or max(dates)) - (lo or min(dates))).total_seconds() / 86400
    else:
        span = 0
    reviews = [e for e in events if e["event_type"] == "review" and e.get("outcome")]
    found = [e for e in events if e["event_type"] == "misconception_detected"]
    fixed = [e for e in events if e["event_type"] == "misconception_corrected" and e.get("ai_assistance") in ("none", "hint")]
    trans = [e for e in state.evidence.values() if _within(e, lo, hi) and "transfer" in e.get("demonstrates", []) and is_independent(e) and positive(e)
             and (not domain or idset & set(e.get("concept_ids", [])))]

    def ratio(a, b, need=MIN_N):
        return (round(a / b, 3) if b >= need else None, a, b, None if b >= need else f"자료 부족(분모 {b}, 최소 {need})")

    rows = {
        "breadth": (len(assessed) if any(s["points"] for s in sums.values()) else None, len(assessed), len(ids), None if any(s["points"] for s in sums.values()) else "평가 기록 없음"),
        "depth": ratio(sum(ORDER.index(s["level"]) >= 3 for s in assessed), len(assessed)),
        "connection": (sum(e["event_type"] == "conceptual_connection" for e in events) if events else None, None, None, None if events else "학습 사건 없음"),
        "speed": (round(ups / span * 30, 2) if span >= 14 else None, ups, round(span, 1), None if span >= 14 else "관찰 기간이 14일 미만"),
        "retention": ratio(sum(e["outcome"] == "pass" for e in reviews), len(reviews)),
        "transfer": (len(trans) if state.evidence else None, None, None, None if state.evidence else "근거 없음"),
        "self_correction": ratio(min(len(fixed), len(found)), len(found)),
        "independence": ratio(sum(is_independent(e) for e in evs), len(evs)),
    }
    return {"period": {"start": start, "end": end}, "domain": domain, "note": "모든 값은 AI 평가 기록에서 계산한 추정이며 지능이나 채용 적합도를 뜻하지 않는다.",
            "metrics": {k: {"label": DEFINITIONS[k][0], "definition": DEFINITIONS[k][1], "value": v[0], "numerator": v[1], "denominator": v[2], "reason_null": v[3]} for k, v in rows.items()}}


def period_bounds(kind: str, value: str) -> tuple[str, str]:
    """month 2026-01 / quarter 2026-Q1 / year 2026 -> 시작일, 종료일"""
    import calendar
    import re

    if kind == "month" and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        y, m = map(int, value.split("-"))
        a, b = m, m
    elif kind == "quarter" and re.fullmatch(r"\d{4}-Q[1-4]", value):
        y, q = int(value[:4]), int(value[-1])
        a, b = q * 3 - 2, q * 3
    elif kind == "year" and re.fullmatch(r"\d{4}", value):
        y, a, b = int(value), 1, 12
    else:
        from .util import EpistemeError
        raise EpistemeError(f"기간 형식을 확인하세요: {value}", "월간 2026-01, 분기 2026-Q1, 연간 2026 형식입니다.")
    return f"{y}-{a:02d}-01", f"{y}-{b:02d}-{calendar.monthrange(y, b)[1]:02d}"


def report_data(state, start: str, end: str, domain=None) -> dict:
    lo, hi = parse_time(start), end_of_day(end, state.tz)
    events = sorted((e for e in state.events if _within(e, lo, hi)), key=lambda e: parse_time(e["occurred_at"]))
    changes = []
    for cid in state.notes:
        for p in state.summary(cid, as_of=hi)["points"]:
            if parse_time(p["assessed_at"]) >= lo:
                changes.append({"concept_id": cid, "title": state.title(cid), "at": p["assessed_at"], "score": p["score"], "delta": p["delta"],
                                "level": p["level"], "comparable": p["comparable_with_previous"], "explanation": p["explanation"]})
    changes.sort(key=lambda c: parse_time(c["at"]))
    return {"start": start, "end": end, "events": events, "changes": changes, "metrics": metrics(state, start, end, domain)["metrics"],
            "open_questions": [q for q in state.questions.values() if q["status"] in ("new", "in_progress")]}
