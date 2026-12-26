"""이해도 계산. AI가 제안한 항목별 관찰을 결정론적으로 합산한다. 모델을 호출하지 않는다.

- 항목별 현재값 = 그 항목의 가장 최근 유효 관찰(assessed_at 순). 언급되지 않은 항목은 이전 값을 유지한다.
- 종합 = 확인된 항목의 가중 평균, coverage = 확인된 가중치 / 전체 가중치. 미확인은 0점이 아니다.
- 시간이 흘러도 점수는 깎지 않는다. 시간은 신뢰도와 복습 우선순위에만 영향을 준다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache

from .util import REPO_ROOT, EpistemeError, day, load_json, parse_time

INDEPENDENT = {"none", "hint"}
LEVELS = {
    "U": "미확인", "L0": "미습득·오개념", "L1": "인지", "L2": "자기 언어로 설명",
    "L3": "적용", "L4": "전이", "L5": "숙달",
}
STATES = {
    "unknown": "미확인", "misconception": "미습득·오개념", "learning": "학습 중",
    "understood": "이해 확인", "applied": "적용", "mastered": "전이·숙달",
}
LEVEL_STATE = {"U": "unknown", "L0": "misconception", "L1": "learning", "L2": "understood", "L3": "applied", "L4": "mastered", "L5": "mastered"}
REVIEW_DAYS = {"L0": 2, "L1": 4, "L2": 10, "L3": 21, "L4": 45, "L5": 90}


@lru_cache(maxsize=None)
def rubric(version: str = "v1") -> dict:
    path = REPO_ROOT / "schemas" / "rubrics" / f"rubric-{version}.json"
    if not str(version).replace(".", "").isalnum() or not path.is_file():
        raise EpistemeError(f"알 수 없는 rubric 버전입니다: {version}", "schemas/rubrics/ 폴더에 있는 버전을 쓰세요.")
    return load_json(path)


def aggregate(dims: dict[str, float | None], rb: dict) -> dict:
    """항목 점수 -> 종합 추정치와 coverage. 최소 coverage 미만이면 score는 null, 잠정치는 따로 준다."""
    total = sum(d["weight"] for d in rb["dimensions"])
    known = [(d["weight"], dims[d["key"]]) for d in rb["dimensions"] if dims.get(d["key"]) is not None]
    w = sum(x for x, _ in known)
    coverage = round(w / total, 4)
    est = round(sum(x * s for x, s in known) / w, 1) if w else None
    firm = coverage >= rb["min_coverage"]
    status = "none" if est is None else "insufficient" if not firm else "provisional" if coverage < rb["firm_coverage"] else "estimated"
    return {"score": est if firm else None, "provisional": est if not firm else None, "coverage": coverage, "status": status}


def is_independent(ev: dict) -> bool:
    return ev.get("ai_assistance", "unknown") in INDEPENDENT and ev.get("kind") not in ("self_report", "ai_observation")


def positive(ev: dict) -> bool:
    return ev.get("polarity", "positive") == "positive"


def gate(dim: str, score: float, evs: list[dict], rb: dict) -> tuple[float, str | None]:
    """AI 도움을 받은 결과만으로는 높은 점수를 인정하지 않는다."""
    if score > rb["assisted_cap"] and not any(is_independent(e) and positive(e) for e in evs):
        return float(rb["assisted_cap"]), "독립 수행 근거가 없어 상한을 적용함"
    return float(score), None


def dim_confidence(obs: list[dict], ev: dict, rb: dict, at: datetime) -> float:
    c = rb["confidence"]
    last = obs[-1]
    evs = [ev[i] for i in last["evidence_ids"] if i in ev]
    if not evs:
        return 0.0
    quality = max(c["quality"].get(e.get("kind"), 0.2) for e in evs)
    indep = max(c["independence"].get(e.get("ai_assistance", "unknown"), 0.3) for e in evs)
    agree = {day(o["at"]) for o in obs if abs(o["score"] - last["score"]) <= 20 and any(is_independent(ev[i]) for i in o["evidence_ids"] if i in ev)}
    rep = c["repetition"][str(min(3, max(1, len(agree))))] if agree else 0.0
    days = max(0.0, (at - parse_time(last["at"])).total_seconds() / 86400)
    recency = 0.5 ** (days / c["recency_half_life_days"])
    w = c["weights"]
    return round(w["quality"] * quality + w["independence"] * indep + w["repetition"] * rep + w["recency"] * recency, 4)


def level(dims: dict, obs: dict[str, list[dict]], ev: dict, coverage: float, score, active_misconception: bool) -> str:
    """행동 근거의 단계. 점수만으로는 L2 이상이 되지 않는다."""
    val = lambda k: dims.get(k) if dims.get(k) is not None else -1
    if all(v is None for v in dims.values()) or not dims:
        return "U"

    def shown(dim, what):
        """현재 점수를 만든 관찰 이후로 유효한, 독립적이고 긍정적인 행동 근거가 있는가"""
        rows = obs.get(dim) or []
        return any(is_independent(ev[i]) and positive(ev[i]) and what in ev[i].get("demonstrates", []) for o in rows for i in o["evidence_ids"] if i in ev)

    low = max(val("recognition"), val("mechanism"))
    if low < 25 and max(val(k) for k in dims) < 25 or (active_misconception and val("mechanism") <= 25 and val("recognition") < 50):
        return "L0"
    out = "L1"
    if val("mechanism") >= 50 and shown("mechanism", "explanation") and not active_misconception:
        out = "L2"
        if val("application") >= 60 and shown("application", "application"):
            out = "L3"
            if val("transfer") >= 60 and shown("transfer", "transfer"):
                out = "L4"
                dates = {day(ev[i]["occurred_at"]) for rows in obs.values() for o in rows for i in o["evidence_ids"] if i in ev and is_independent(ev[i]) and positive(ev[i])}
                if coverage >= 0.9 and (score or 0) >= 85 and len(dates) >= 3:
                    out = "L5"
    return out


def effective(assessments: list[dict], known_at: datetime | None = None) -> list[dict]:
    """정정·거절된 평가를 제외한 유효 평가. known_at을 주면 그때까지 기록된 내용만 본다."""
    rows = [a for a in assessments if known_at is None or parse_time(a["recorded_at"]) <= known_at]
    dead, reviewed = set(), set()
    for r in rows:
        if r.get("record") == "status":
            if r["action"] in ("supersede", "reject"):
                dead.add(r["target_id"])
            elif r["action"] == "human_review":
                reviewed.add(r["target_id"])
        elif r.get("supersedes"):
            dead.add(r["supersedes"])
    out = [{**a, "human_reviewed": a["assessment_id"] in reviewed} for a in rows
           if a.get("record") != "status" and a["assessment_id"] not in dead and a.get("assessor", {}).get("type") != "self_report"]
    return sorted(out, key=lambda a: (parse_time(a["assessed_at"]), a["recorded_at"], a["assessment_id"]))


def misconceptions_open(events: list[dict], at: datetime | None = None) -> bool:
    """마지막 오개념 발견 이후 교정 기록이 있는지"""
    rows = sorted((e for e in events if e["event_type"] in ("misconception_detected", "misconception_corrected") and (at is None or parse_time(e["occurred_at"]) <= at)),
                  key=lambda e: (parse_time(e["occurred_at"]), e["event_type"] == "misconception_corrected"))
    return bool(rows) and rows[-1]["event_type"] == "misconception_detected"


def timeline(assessments, ev: dict, events=(), rb: dict | None = None, as_of: datetime | None = None, known_at: datetime | None = None) -> list[dict]:
    """평가마다 한 점씩, 그 시점의 상태를 다시 계산한다. 뒤늦게 도착한 평가도 제 날짜에 끼워 넣는다."""
    rb = rb or rubric()
    keys = [d["key"] for d in rb["dimensions"]]
    obs: dict[str, list[dict]] = {}
    points = []
    for a in effective(assessments, known_at):
        at = parse_time(a["assessed_at"])
        if as_of and at > as_of:
            break
        caps = {}
        for k, d in (a.get("dimensions") or {}).items():
            if k not in keys or not d or d.get("score") is None:
                continue
            ids = d.get("evidence_ids") or a.get("evidence_ids") or []
            score, why = gate(k, d["score"], [ev[i] for i in ids if i in ev], rb)
            if why:
                caps[k] = {"proposed": d["score"], "reason": why}
            obs.setdefault(k, []).append({"score": score, "at": a["assessed_at"], "evidence_ids": ids})
        dims = {k: (obs[k][-1]["score"] if k in obs else None) for k in keys}
        agg = aggregate(dims, rb)
        point = {
            "assessment_id": a["assessment_id"], "assessed_at": a["assessed_at"], "recorded_at": a["recorded_at"],
            "rubric_version": rb["version"], "original_rubric": a.get("rubric_version", "v1"),
            **agg, "dimensions": dims, "capped": caps,
            "confidence": confidence(obs, ev, rb, at),
            "level": level(dims, obs, ev, agg["coverage"], agg["score"], misconceptions_open(events, at)),
            "explanation": a.get("change_explanation", ""), "assessor": a.get("assessor", {}), "human_reviewed": a["human_reviewed"],
        }
        point["comparable_key"] = rb["version"] + ":" + ",".join(k for k in keys if dims[k] is not None)
        prev = points[-1] if points else None
        point["delta"] = round(agg["score"] - prev["score"], 1) if prev and prev["score"] is not None and agg["score"] is not None else None
        point["comparable_with_previous"] = bool(prev and prev["comparable_key"] == point["comparable_key"])
        points.append(point)
    if points:
        points[-1]["_obs"] = obs
    return points


def confidence(obs, ev, rb, at) -> float | None:
    ws = [(d["weight"], dim_confidence(obs[d["key"]], ev, rb, at)) for d in rb["dimensions"] if obs.get(d["key"])]
    return round(sum(w * c for w, c in ws) / sum(w for w, _ in ws), 2) if ws else None


def summarize(assessments, ev, events=(), rb=None, as_of=None, known_at=None, now=None) -> dict:
    """현재 상태 요약. now를 주면 신뢰도의 최신성만 now 기준으로 다시 계산한다."""
    rb = rb or rubric()
    pts = timeline(assessments, ev, events, rb, as_of, known_at)
    base = {"level": "U", "state": "unknown", "score": None, "provisional": None, "coverage": 0.0, "confidence": None, "status": "none",
            "dimensions": {d["key"]: None for d in rb["dimensions"]}, "last_verified": None, "peak": None, "points": [],
            "rubric_version": rb["version"], "review_due": None, "human_reviewed": False, "active_misconception": misconceptions_open(events, as_of)}
    if not pts:
        if base["active_misconception"]:
            base["level"], base["state"] = "L0", "misconception"
        return base
    last = pts[-1]
    obs = last.pop("_obs")
    conf = confidence(obs, ev, rb, now) if now else last["confidence"]
    lvl = last["level"]
    if base["active_misconception"] and lvl not in ("L0", "L1"):
        lvl = "L1"  # 마지막 평가 이후 오개념이 발견되면 재검증 전까지 이해 확인으로 두지 않는다
    comparable = [p for p in pts if p["comparable_key"] == last["comparable_key"] and p["score"] is not None]
    peak = max(comparable, key=lambda p: p["score"]) if comparable else None
    ev_ids = [i for rows in obs.values() for o in rows for i in o["evidence_ids"] if i in ev]
    indep = [i for i in ev_ids if is_independent(ev[i])]
    return {**base, **{k: last[k] for k in ("score", "provisional", "coverage", "status", "dimensions", "capped", "human_reviewed", "explanation", "assessor")},
            "level": lvl, "state": LEVEL_STATE[lvl], "confidence": conf, "last_verified": last["assessed_at"], "points": pts,
            "peak": {"score": peak["score"], "at": peak["assessed_at"]} if peak else None,
            "review_due": (parse_time(last["assessed_at"]) + timedelta(days=REVIEW_DAYS.get(lvl, 4))).isoformat(),
            "independent_evidence": len(set(indep)), "total_evidence": len(set(ev_ids)),
            "implementation_experience": any(ev[i].get("kind") == "project_artifact" for i in ev_ids),
            "independent_application": any("application" in ev[i].get("demonstrates", []) and positive(ev[i]) for i in indep)}


def forgetting_risk(last_verified, lvl: str, now: datetime | None = None) -> float | None:
    """망각 가능성 추정(0~1). 이해도 점수와는 별개의 값이다."""
    if not last_verified:
        return None
    now = now or datetime.now(timezone.utc)
    days = max(0.0, (now - parse_time(last_verified)).total_seconds() / 86400)
    return round(1 - 0.5 ** (days / REVIEW_DAYS.get(lvl, 4)), 2)
