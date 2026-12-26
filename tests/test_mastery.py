"""이해도 계산: 상승·하락·미확인·부분 평가·지연 도착·정정·rubric 변경·시간 경과·높은 AI 지원"""
import copy
from datetime import timedelta

import pytest

from episteme import mastery as m
from episteme.util import EpistemeError, end_of_day, parse_time

RB = m.rubric("v1")


def ev(i, kind="user_explanation", assist="none", demo=("explanation",), pol="positive", at="2026-01-01"):
    return {"evidence_id": i, "kind": kind, "ai_assistance": assist, "demonstrates": list(demo), "polarity": pol, "occurred_at": at, "recorded_at": at + "T12:00:00+00:00", "content": i}


def asm(i, at, dims, ids=("e1",), rec=None, **k):
    return {"assessment_id": i, "concept_id": "c", "assessed_at": at, "recorded_at": rec or at + "T12:00:00+00:00", "rubric_version": "v1", "assessor": {"type": "ai"},
            "evidence_ids": list(ids), "dimensions": {d: {"score": s, "evidence_ids": list(ids)} for d, s in dims.items()}, **k}


E1 = {"e1": ev("e1")}


def test_unknown_is_null_not_zero():
    s = m.summarize([], {})
    assert (s["level"], s["score"], s["coverage"], s["confidence"]) == ("U", None, 0.0, None)
    assert all(v is None for v in s["dimensions"].values())


def test_weighted_mean_ignores_unverified_dimensions():
    s = m.summarize([asm("a1", "2026-01-01", {"recognition": 80, "mechanism": 60, "integration": 40})], E1)
    assert s["score"] == round((10 * 80 + 25 * 60 + 20 * 40) / 55, 1)
    assert s["coverage"] == 0.55 and s["status"] == "provisional"


def test_low_coverage_gives_provisional_only():
    s = m.summarize([asm("a1", "2026-01-01", {"mechanism": 90})], E1)
    assert s["score"] is None and s["provisional"] == 90 and s["status"] == "insufficient"


def test_score_rises_and_falls():
    dims = {"recognition": 60, "mechanism": 50, "integration": 50}
    s = m.summarize([asm("a1", "2026-01-01", dims), asm("a2", "2026-01-10", {k: 80 for k in dims}), asm("a3", "2026-01-20", {"mechanism": 30})], E1)
    scores = [p["score"] for p in s["points"]]
    assert scores[1] > scores[0] and scores[2] < scores[1]
    assert s["points"][2]["delta"] < 0 and s["peak"]["score"] == scores[1]


def test_partial_assessment_keeps_other_dimensions():
    s = m.summarize([asm("a1", "2026-01-01", {"recognition": 80, "mechanism": 70}), asm("a2", "2026-01-05", {"application": 60})], E1)
    assert s["dimensions"]["recognition"] == 80 and s["dimensions"]["application"] == 60
    assert s["points"][1]["comparable_with_previous"] is False


def test_late_arrival_is_placed_by_assessed_date():
    a = [asm("a2", "2026-01-10", {"mechanism": 80, "recognition": 80}), asm("a1", "2026-01-01", {"mechanism": 20, "recognition": 30}, rec="2026-02-01T00:00:00+00:00")]
    s = m.summarize(a, E1)
    assert [p["assessment_id"] for p in s["points"]] == ["a1", "a2"] and s["dimensions"]["mechanism"] == 80


def test_superseded_assessment_is_recomputed_but_record_remains():
    a = [asm("a1", "2026-01-01", {"mechanism": 40, "recognition": 40}), asm("a2", "2026-01-05", {"mechanism": 90, "recognition": 90}),
         {"record": "status", "target_id": "a2", "action": "supersede", "recorded_at": "2026-01-06T00:00:00+00:00"}]
    assert m.summarize(a, E1)["dimensions"]["mechanism"] == 40
    before = m.summarize(a, E1, known_at=parse_time("2026-01-05T23:00:00+00:00"))
    assert before["dimensions"]["mechanism"] == 90, "정정 전에 알고 있던 상태를 재현할 수 있어야 한다"


def test_replacement_supersedes():
    a = [asm("a1", "2026-01-01", {"mechanism": 90, "recognition": 90}), asm("a2", "2026-01-01", {"mechanism": 50, "recognition": 50}, supersedes="a1")]
    s = m.summarize(a, E1)
    assert len(s["points"]) == 1 and s["dimensions"]["mechanism"] == 50


def test_as_of_snapshot():
    a = [asm("a1", "2026-01-01", {"mechanism": 40, "recognition": 40}), asm("a2", "2026-03-01", {"mechanism": 90, "recognition": 90})]
    assert m.summarize(a, E1, as_of=end_of_day("2026-02-01"))["dimensions"]["mechanism"] == 40
    assert m.summarize(a, E1, as_of=end_of_day("2025-12-01"))["level"] == "U"


def test_rubric_change_recomputes_without_touching_records():
    rb2 = copy.deepcopy(RB)
    rb2["version"] = "v2"
    rb2["dimensions"][0]["weight"], rb2["dimensions"][1]["weight"] = 25, 10
    a = [asm("a1", "2026-01-01", {"recognition": 100, "mechanism": 40, "integration": 50})]
    frozen = copy.deepcopy(a)
    s1, s2 = m.summarize(a, E1), m.summarize(a, E1, rb=rb2)
    assert s1["score"] != s2["score"] and a == frozen
    assert s1["points"][0]["comparable_key"] != s2["points"][0]["comparable_key"]


def test_time_lowers_confidence_and_raises_risk_but_not_score():
    a = [asm("a1", "2026-01-01", {"recognition": 80, "mechanism": 80})]
    t0 = parse_time("2026-01-01")
    now, later = m.summarize(a, E1, now=t0), m.summarize(a, E1, now=t0 + timedelta(days=365))
    assert now["score"] == later["score"] and now["dimensions"] == later["dimensions"]
    assert later["confidence"] < now["confidence"]
    assert m.forgetting_risk("2026-01-01", "L2", t0 + timedelta(days=30)) > m.forgetting_risk("2026-01-01", "L2", t0 + timedelta(days=3))


@pytest.mark.parametrize("assist", ["guided", "substantial", "full", "unknown"])
def test_ai_assisted_result_is_capped_and_not_applied_level(assist):
    e = {"e1": ev("e1", "project_artifact", assist, ("explanation", "application", "transfer"))}
    s = m.summarize([asm("a1", "2026-01-01", {k["key"]: 95 for k in RB["dimensions"]})], e)
    assert s["score"] == 50 and s["level"] == "L1" and s["capped"]["application"]["proposed"] == 95
    assert s["implementation_experience"] is True and s["independent_application"] is False


def test_level_needs_behaviour_not_threshold():
    dims = {k["key"]: 90 for k in RB["dimensions"]}
    only_talk = m.summarize([asm("a1", "2026-01-01", dims)], E1)
    assert only_talk["level"] == "L2", "적용 근거가 없으면 점수가 높아도 L3가 아니다"
    applied = {"e1": ev("e1", demo=("explanation", "application"))}
    assert m.summarize([asm("a1", "2026-01-01", dims)], applied)["level"] == "L3"
    moved = {"e1": ev("e1", demo=("explanation", "application", "transfer"))}
    assert m.summarize([asm("a1", "2026-01-01", dims)], moved)["level"] == "L4", "한 번의 검증으로 숙달이 되지 않는다"


def test_mastery_needs_repeated_independent_dates():
    demo = ("explanation", "application", "transfer")
    e = {f"e{i}": ev(f"e{i}", demo=demo, at=f"2026-0{i}-01") for i in (1, 2, 3)}
    a = [asm(f"a{i}", f"2026-0{i}-01", {k["key"]: 90 for k in RB["dimensions"]}, ids=(f"e{i}",)) for i in (1, 2, 3)]
    assert m.summarize(a[:2], e)["level"] == "L4" and m.summarize(a, e)["level"] == "L5"
    assert m.summarize(a, e)["confidence"] > m.summarize(a[:1], e)["confidence"]


def test_negative_evidence_gives_l0():
    e = {"e1": ev("e1", pol="negative")}
    assert m.summarize([asm("a1", "2026-01-01", {"recognition": 10, "mechanism": 0})], e)["level"] == "L0"


def test_open_misconception_blocks_understood():
    bad = [{"event_type": "misconception_detected", "occurred_at": "2026-01-05", "concept_ids": ["c"]}]
    a = [asm("a1", "2026-01-01", {"recognition": 90, "mechanism": 90})]
    assert m.summarize(a, E1)["level"] == "L2" and m.summarize(a, E1, bad)["level"] == "L1"
    fixed = bad + [{"event_type": "misconception_corrected", "occurred_at": "2026-01-06", "concept_ids": ["c"]}]
    assert m.summarize(a, E1, fixed)["level"] == "L2"


def test_self_report_never_mixes_into_ai_score():
    a = asm("a1", "2026-01-01", {"mechanism": 100, "recognition": 100})
    a["assessor"] = {"type": "self_report"}
    assert m.summarize([a], E1)["level"] == "U"


def test_peak_uses_only_comparable_history():
    a = [asm("a1", "2026-01-01", {"recognition": 100, "mechanism": 100}), asm("a2", "2026-01-05", {"limits": 20})]
    s = m.summarize(a, E1)
    assert s["peak"]["score"] == s["score"], "평가 범위가 달라진 과거 최고값과 섞지 않는다"


def test_unknown_rubric_rejected():
    with pytest.raises(EpistemeError):
        m.rubric("../../etc")
