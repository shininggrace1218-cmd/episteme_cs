"""작업공간 전체 점검"""
from __future__ import annotations

from . import ledger
from .state import DOMAINS, RELATIONS, State
from .util import EpistemeError, parse_time
from .workspace import Workspace


def check(ws: Workspace) -> list[dict]:
    out: list[dict] = []
    add = lambda sev, msg, hint="", where="": out.append({"severity": sev, "message": msg, "hint": hint, "where": where})
    for name in ledger.NAMES:
        try:
            ledger.load(ws, name, verify=True)
        except EpistemeError as e:
            add("error", e.message, e.hint, ledger.NAMES[name])
    if out:
        return out
    s = State(ws)
    for p in s.problems:
        add("error", p["message"], p["hint"], p["file"])
    slugs: dict[str, str] = {}
    for cid, n in s.notes.items():
        slug = str(n.meta.get("slug") or "")
        if not slug or not slug.replace("-", "").isalnum() or not slug.isascii():
            add("error", f"{n.rel}: 주소용 이름(slug)이 올바르지 않습니다: {slug!r}", "영문 소문자, 숫자, - 만 쓰세요.", n.rel)
        elif slug in slugs:
            add("error", f"{n.rel}: slug '{slug}'이(가) {slugs[slug]}와 겹칩니다.", "둘 중 하나의 slug를 바꾸세요.", n.rel)
        slugs[slug] = n.rel
        if n.meta.get("domain") not in DOMAINS:
            add("warn", f"{n.rel}: 알 수 없는 분야입니다: {n.meta.get('domain')}", "schemas/domains.json에 있는 키를 쓰세요.", n.rel)
        for name, (_, edited) in n.autos().items():
            if edited:
                add("warn", f"{n.rel}: 자동으로 만드는 '{name}' 구역이 직접 수정되었습니다.", "관리 화면의 Home에서 내 글을 메모로 옮기거나 자동 생성본으로 되돌릴 수 있습니다.", n.rel)
    for e in s.edges.values():
        if e["relation_type"] not in RELATIONS:
            add("error", f"알 수 없는 관계 종류: {e['relation_type']}", "", e["edge_id"])
        for end in ("source_id", "target_id"):
            if e[end] not in s.notes:
                add("warn", f"관계 {e['edge_id']}가 없는 개념을 가리킵니다: {e[end]}", "노트를 지웠다면 무시해도 됩니다. 화면에는 나오지 않습니다.", e["edge_id"])
    ev, seen = set(s.evidence), set()
    for e in s.events:
        if e["event_id"] in seen:
            add("error", f"학습 사건이 두 번 기록되었습니다: {e['event_id']}")
        seen.add(e["event_id"])
        for i in e["evidence_ids"]:
            if i not in ev:
                add("error", f"사건 {e['event_id']}의 근거가 없습니다: {i}")
        try:
            parse_time(e["occurred_at"])
        except ValueError:
            add("error", f"사건 {e['event_id']}의 날짜가 잘못되었습니다.")
    for a in s.assessments:
        if a.get("record") == "status":
            continue
        for k, d in a["dimensions"].items():
            if not 0 <= d["score"] <= 100:
                add("error", f"평가 {a['assessment_id']}의 {k} 점수가 범위를 벗어났습니다.")
            for i in d["evidence_ids"]:
                if i not in ev:
                    add("error", f"평가 {a['assessment_id']}의 근거가 없습니다: {i}")
    for c in s.prerequisite_cycles():
        add("warn", "선수 지식이 순환합니다: " + " → ".join(s.title(x) for x in c), "관계 중 하나를 related_to로 바꾸거나 해제하세요.")
    for b in s.broken_links():
        add("warn", f"{b['file']}: 연결할 노트가 없습니다: [[{b['target']}]]", "이름을 고치거나 새 노트를 만드세요.", b["file"])
    return out
