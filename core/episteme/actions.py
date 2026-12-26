"""관리 화면과 CLI가 함께 쓰는 편집·정정 동작"""
from __future__ import annotations

from . import ledger, vault
from .growth import DEFINITIONS, period_bounds, report_data
from .mastery import rubric
from .notes import Note, NoteError
from .package import save_version
from .state import EVENT_TYPES, GROWTH, State
from .util import EpistemeError, day, make_id, now_iso, sha
from .workspace import Workspace


def _note(state, kind, nid) -> Note:
    pool = {"concept": state.notes, "growth": state.growth}.get(kind)
    if pool is None or nid not in pool:
        raise EpistemeError("노트를 찾을 수 없습니다.")
    return pool[nid]


def read_note(ws: Workspace, rel: str) -> dict:
    if not rel.startswith("vault/") or not rel.endswith(".md"):
        raise EpistemeError("vault 안의 Markdown 노트만 열 수 있습니다.")
    text = ws.read_text(rel)
    if text is None:
        raise EpistemeError("노트를 찾을 수 없습니다.")
    return {"file": rel, "text": text, "hash": sha(text)}


def save_note(ws: Workspace, rel: str, text: str, base_hash: str, force: bool = False) -> dict:
    """편집 저장. 연 뒤에 파일이 바뀌었거나 속성이 깨졌으면 저장하지 않는다."""
    current = read_note(ws, rel)
    text = text.replace("\r\n", "\n")
    if current["hash"] != base_hash and not force:
        return {"status": "conflict", "current": current["text"], "hash": current["hash"], "message": "여는 동안 다른 곳(Obsidian 등)에서 이 노트가 바뀌었습니다."}
    parsed = Note.parse(rel, text)
    try:
        old_id = Note.parse(rel, current["text"]).meta.get("id")
    except NoteError:
        old_id = parsed.meta.get("id")
    if old_id and parsed.meta.get("id") != old_id:
        raise EpistemeError("속성의 id는 바꿀 수 없습니다.", f"id를 {old_id}(으)로 되돌려 주세요.")
    with ws.transaction("edit note") as tx:
        if old_id:
            save_version(tx, Note(rel, {"id": old_id}, ""))
            parsed.meta["updated_at"] = now_iso(ws.tz)
            if rel.startswith(GROWTH) and parsed.meta.get("review_status") == "ai_draft":
                parsed.meta["review_status"] = "user_edited"
        tx.write(rel, parsed.text())
        try:
            info = vault.rebuild(tx)
        except EpistemeError as e:  # 다른 노트가 깨져 있어도 지금 고친 내용은 저장한다
            info = {"messages": [e.message], "auto_conflicts": []}
    saved = read_note(ws, rel)
    return {"status": "saved", **saved, **info}


def versions(ws: Workspace, nid: str) -> list[dict]:
    if "/" in nid or "\\" in nid or ".." in nid:
        raise EpistemeError("잘못된 ID입니다.")
    out = []
    for r in reversed(ws.list(f"archive/note_versions/{nid}", ".md")):
        s = r.rsplit("/", 1)[-1]
        out.append({"file": r, "at": f"{s[:4]}-{s[4:6]}-{s[6:8]} {s[8:10]}:{s[10:12]}:{s[12:14]}", "text": ws.read_text(r)})
    return out


def assessment_action(ws: Workspace, aid: str, action: str, reason: str = "") -> dict:
    if action not in ("supersede", "reject", "human_review"):
        raise EpistemeError("알 수 없는 동작입니다.")
    if action != "human_review" and not reason.strip():
        raise EpistemeError("정정 이유를 적어 주세요.", "나중에 왜 바꿨는지 알 수 있도록 기록으로 남깁니다.")
    with ws.transaction("assessment " + action) as tx:
        state = State(tx)
        a = next((x for x in state.assessments if x.get("assessment_id") == aid and x.get("record") != "status"), None)
        if not a:
            raise EpistemeError("평가를 찾을 수 없습니다.")
        if any(x.get("target_id") == aid and x.get("action") == action for x in state.assessments):
            raise EpistemeError("이미 처리된 평가입니다.")
        at = now_iso(ws.tz)
        ledger.append(tx, "assessments", {"record": "status", "target_id": aid, "concept_id": a["concept_id"], "action": action, "reason": reason, "by": "user", "recorded_at": at})
        if action != "human_review":
            ledger.append(tx, "learning_events", _event(state, "assessment_superseded", a["concept_id"], f"사용자가 {day(a['assessed_at'])} 평가를 {'정정' if action == 'supersede' else '거절'}했다: {reason}", at, aid))
        vault.rebuild(tx)
    return {"status": "ok"}


def _event(state, kind, cid, text, at, salt=""):
    return {"event_id": make_id("le", kind, cid, text, at, salt), "session_id": None, "event_type": kind, "occurred_at": at, "concept_ids": [cid] if cid else [], "observed_behavior": text, "interpretation": "", "evidence_ids": [],
            "competency_ids": [], "ai_assistance": "none", "outcome": None, "corrects_event_id": None, "public_summary": None, "review_status": "user", "visibility": "private",
            "assessor": {"type": "user", "model": None}, "rubric_version": state.rubric["version"], "provenance": {"origin": "admin"}}


def self_report(ws: Workspace, cid: str, scores: dict, comment: str) -> dict:
    """본인이 매긴 점수. AI 추정치와 섞지 않고 따로 기록한다."""
    keys = {d["key"] for d in rubric(ws.config.get("active_rubric", "v1"))["dimensions"]}
    dims = {k: {"score": float(v), "rationale": comment, "evidence_ids": [], "assessor_confidence": None} for k, v in scores.items() if v not in (None, "")}
    if not dims or set(dims) - keys or any(not 0 <= d["score"] <= 100 for d in dims.values()):
        raise EpistemeError("0에서 100 사이의 점수를 하나 이상 입력하세요.")
    with ws.transaction("self report") as tx:
        state = State(tx)
        _note(state, "concept", cid)
        at = now_iso(ws.tz)
        ledger.append(tx, "assessments", {"assessment_id": make_id("a", "self", cid, at), "concept_id": cid, "assessed_at": at, "rubric_version": state.rubric["version"], "assessor": {"type": "self_report", "model": None}, "dimensions": dims, "evidence_ids": [],
                                          "change_explanation": comment, "uncertainty": "", "proposed_level": None, "previous_assessment_id": None, "supersedes": None, "visibility": "private"})
    return {"status": "ok"}


def request_reassessment(ws: Workspace, cid: str, note: str = "") -> dict:
    with ws.transaction("reassessment request") as tx:
        state = State(tx)
        _note(state, "concept", cid)
        text = f"{state.title(cid)}에 대한 재검증을 요청함" + (f": {note}" if note else "")
        qid = make_id("q", "reassess", cid)
        old = state.questions.get(qid, {})
        ledger.append(tx, "questions", {"question_id": qid, "text": text, "status": "new", "importance": "high", "concept_ids": [cid], "prerequisite_ids": [], "next_step": "ChatGPT에서 '복습'이라고 말해 설명·적용 질문에 답하기", "asked_at": now_iso(ws.tz), "revision": old.get("revision", 0) + 1, "visibility": "private"})
        vault.rebuild(tx)
    return {"status": "ok"}


def set_question(ws: Workspace, qid: str, status: str) -> dict:
    if status not in ("new", "in_progress", "resolved", "on_hold"):
        raise EpistemeError("알 수 없는 상태입니다.")
    with ws.transaction("question") as tx:
        state = State(tx)
        if qid not in state.questions:
            raise EpistemeError("질문을 찾을 수 없습니다.")
        q = {k: v for k, v in state.questions[qid].items() if k not in ("recorded_at", "first_recorded_at")}
        ledger.append(tx, "questions", {**q, "status": status, "revision": q.get("revision", 1) + 1})
        vault.rebuild(tx)
    return {"status": "ok"}


def growth_report(ws: Workspace, kind: str, value: str) -> dict:
    """기간 보고서 틀. 숫자와 목록은 기록에서 계산하고, 해석은 비워 둔다."""
    start, end = period_bounds(kind, value)
    label = {"month": "월간", "quarter": "분기", "year": "연간"}[kind]
    with ws.transaction("growth report") as tx:
        state = State(tx)
        vault.guard(state)
        gid = make_id("g", "report", kind, value)
        data = report_data(state, start, end)
        at = now_iso(ws.tz)
        old = state.growth.get(gid)
        if old:
            note = old
        else:
            title = f"{value} {label} 성장 보고서"
            note = Note(vault.unique_rel(tx, GROWTH, f"{end} {title}"), {"id": gid, "kind": {"month": "report_monthly", "quarter": "report_quarterly", "year": "report_annual"}[kind], "title": title, "date": min(end, at[:10]), "period_start": start, "period_end": end,
                        "concepts": [], "evidence_ids": [], "authored_by": "system", "model": None, "review_status": "ai_draft", "uncertainties": [], "visibility": "private", "created_at": at, "updated_at": at, "schema_version": "1.0"}, "## 해석\n\n_이 부분은 ChatGPT에 '나의 성장 분석'을 요청하거나 직접 적어 채웁니다._\n\n")
        note.meta["concepts"] = sorted({c for e in data["events"] for c in e["concept_ids"] if c in state.notes})
        note.meta["updated_at"] = at
        ok = note.set_auto("report", report_markdown(state, data), "기록에서 계산한 내용")
        tx.write(note.rel, note.text())
        vault.rebuild(tx)
    return {"status": "ok" if ok else "conflict", "file": note.rel, "id": gid}


def report_markdown(state, data) -> str:
    if not data["events"] and not data["changes"]:
        return f"{data['start']} ~ {data['end']}: 이 기간에는 기록이 없어 평가할 수 없습니다."
    L = [f"기간: {data['start']} ~ {data['end']}. 모든 수치는 AI 추정 기록에서 계산했다.", "", "| 지표 | 값 | 정의 |", "|---|---|---|"]
    for k, m in data["metrics"].items():
        v = m["value"]
        shown = f"평가 불가({m['reason_null']})" if v is None else f"{round(v * 100)}% ({m['numerator']}/{m['denominator']})" if k in ("depth", "retention", "self_correction", "independence") else str(v)
        L.append(f"| {DEFINITIONS[k][0]} | {shown} | {DEFINITIONS[k][1]} |")
    groups = [("새로 이해한 것", ("breakthrough", "independent_explanation")), ("개념 연결", ("conceptual_connection",)), ("오개념 발견과 교정", ("misconception_detected", "misconception_corrected")), ("적용과 전이", ("application", "transfer", "project_milestone")), ("남은 공백과 질문", ("gap_discovered", "question", "forgetting_observed"))]
    for name, kinds in groups:
        rows = [e for e in data["events"] if e["event_type"] in kinds]
        if rows:
            L += ["", f"**{name}**", ""] + [f"- {day(e['occurred_at'])} {EVENT_TYPES[e['event_type']]}: {e['observed_behavior']}" for e in rows]
    if data["changes"]:
        L += ["", "**이해도 변화**", ""]
        for c in data["changes"]:
            d = "첫 평가" if c["delta"] is None else f"{c['delta']:+g}" + ("" if c["comparable"] else " (평가 범위가 달라 직접 비교 주의)")
            L.append(f"- {day(c['at'])} {state.title(c['concept_id'])}: {c['level']}, {'종합 점수 없음' if c['score'] is None else round(c['score'])}, {d}")
    return "\n".join(L)
