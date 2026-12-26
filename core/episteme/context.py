"""ChatGPT에 전달할 크기 제한 컨텍스트. 비공개 파일이며 사용자가 직접 골라 전달한다."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from . import review, vault
from .mastery import LEVELS
from .state import EVENT_TYPES, RELATIONS, State, domain_name
from .util import day, dump_json, norm, now_iso, sha


def relevance(state: State, query: str) -> list[str]:
    words = [norm(w) for w in re.split(r"[\s,./]+", query or "") if len(norm(w)) >= 2]
    whole, scored = norm(query), []
    for cid, n in state.notes.items():
        names = [norm(x) for x in (n.meta.get("title"), n.meta.get("title_en"), *(n.meta.get("aliases") or [])) if x]
        desc = norm(n.meta.get("description"))
        s = 0
        for nm in names:
            if nm and nm == whole:
                s += 20
            elif len(nm) >= 2 and nm in whole:
                s += 10
        for w in words:
            s += 5 * any(w in nm or (len(nm) >= 2 and nm in w) for nm in names) + (w in desc)
        if s:
            scored.append((-s, cid))
    return [c for _, c in sorted(scored)]


def build(ws, query: str = "", domain: str | None = None, max_chars: int = 24000, save: bool = True) -> dict:
    state = State(ws)
    vault.guard(state)
    now = datetime.now(timezone.utc)
    rev = state.revision()
    queue = review.queue(state, now)
    if query:
        core = relevance(state, query)[:8]
        basis = f"질문 '{query}'과(와) 관련된 개념"
    elif domain:
        core = [c for c, n in state.notes.items() if n.meta.get("domain") == domain and state.summary(c)["level"] != "U"][:12]
        basis = f"분야 '{domain_name(domain)}'"
    else:
        recent = [c for e in sorted(state.events, key=lambda e: e["occurred_at"], reverse=True)[:12] for c in e["concept_ids"]]
        core = list(dict.fromkeys([q["concept_id"] for q in queue[:4]] + recent + [n["concept_id"] for n in review.next_learning(state, 4)]))[:10]
        basis = "최근 학습·복습 대기·다음 학습 후보"
    core = [c for c in core if c in state.notes]
    near = [c for c in dict.fromkeys(p for c in core for p in [*state.prerequisites(c), *state.dependents(c)[:2]]) if c not in core][:12]

    head = [f"# EPISTEME 학습 컨텍스트 (비공개)", "", f"- base_revision: {rev}", f"- generated_at: {now_iso(ws.tz)}", f"- 범위: {basis}", f"- 전체 개념 수: {len(state.notes)}",
            "- 이 파일은 만든 시점의 상태다. 이후의 변경은 들어 있지 않다. 여기에 없는 이해도나 ID를 지어내지 않는다.", "- 학습 반영 패키지의 base_revision에 위 값을 그대로 적는다.", ""]
    prof = state.profile()
    blocks: list[str] = []
    if prof:
        L = ["## 학습자", ""]
        for f, label in vault.PROFILE_LABEL.items():
            v = prof.get(f)
            if v:
                L.append(f"- {label}: " + "; ".join(f"{i['value']} [{vault.BASIS_LABEL.get(i.get('basis'), '?')}]" for i in (v if isinstance(v, list) else [v])))
        blocks.append("\n".join(L) + "\n")
    if core:
        blocks.append("## 관련 개념\n")
        blocks += [concept_text(state, c, now) for c in core]
    if near:
        blocks.append("## 선수·후속 개념\n\n" + "\n".join(line(state, c) for c in near) + "\n")
    open_q = [q for q in state.questions.values() if q["status"] in ("new", "in_progress")]
    open_q.sort(key=lambda q: (not set(q["concept_ids"]) & set(core), {"high": 0, "medium": 1, "low": 2}[q["importance"]]))
    if open_q:
        blocks.append("## 미해결 질문\n\n" + "\n".join(f"- [{q['question_id']}] {q['text']}" for q in open_q[:12]) + "\n")
    due = [q for q in queue if q["is_due"]][:10]
    if due:
        blocks.append("## 복습 대기\n\n" + "\n".join(f"- {q['title']} ({q['concept_id']}): {', '.join(q['reasons'])}" for q in due) + "\n")
    text, omitted = "\n".join(head), 0
    index = ["## 전체 개념 색인", "", "형식: ID | 이름 | 단계. 기존 개념을 다룰 때는 이 ID를 concept_id로 쓴다.", ""]
    index += [f"{c} | {state.title(c)} | {state.summary(c)['level']}" for c in sorted(state.notes, key=lambda c: (state.notes[c].meta.get("domain") or "", c))]
    reserve = min(len("\n".join(index)) + 200, max_chars // 3)
    for b in blocks:
        if len(text) + len(b) + 1 <= max_chars - reserve:
            text += "\n" + b
        else:
            omitted += 1
    kept = 0
    for l in index:
        if len(text) + len(l) + 120 > max_chars:
            break
        text += "\n" + l
        kept += 1
    if kept < len(index):
        text += f"\n(크기 제한으로 색인 {len(index) - kept}줄 생략)"
    if omitted:
        text += f"\n(크기 제한으로 항목 {omitted}개 생략. 주제를 좁혀 다시 만들 수 있음)"
    text += "\n"
    result = {"revision": rev, "generated_at": now_iso(ws.tz), "text": text, "chars": len(text), "concepts": core, "omitted": omitted, "sha256": sha(text)}
    if save:
        with ws.transaction("context") as tx:
            snap = {"at": result["generated_at"], "concepts": {c: {"sections": {k: sha(v)[:16] for k, v in n.sections().items()}, "assessment": (state.summary(c)["points"] or [{}])[-1].get("assessment_id")} for c, n in state.notes.items()}}
            tx.write(f".episteme/revisions/{rev}.json", dump_json(snap))
            tx.write("context/EPISTEME_CONTEXT.md", text)
    return result


def line(state, c) -> str:
    s = state.summary(c)
    return f"- {state.title(c)} ({c}) · {s['level']} {LEVELS[s['level']]} · {vault.fmt_score(s)}"


def concept_text(state, c, now) -> str:
    n, s = state.notes[c], state.summary(c, now=now)
    names = ", ".join([str(n.meta.get("title_en") or ""), *(n.meta.get("aliases") or [])]).strip(", ")
    L = [f"### {state.title(c)} ({c})", "", f"- 이름: {names}", f"- 설명: {n.meta.get('description') or '—'}",
         f"- 이해도(AI 추정): {s['level']} {LEVELS[s['level']]} · {vault.fmt_score(s)} · 확인 범위 {vault.pct(s['coverage'])} · 신뢰도 {vault.pct(s['confidence'])} · 마지막 검증 {day(s['last_verified']) or '없음'}"]
    known = [f"{d['label_ko']} {round(s['dimensions'][d['key']])}" for d in state.rubric["dimensions"] if s["dimensions"][d["key"]] is not None]
    if known:
        L.append("- 항목별: " + ", ".join(known) + " (나머지는 미확인)")
    pre = [f"{state.title(p)}({state.summary(p)['level']})" for p in state.prerequisites(c)]
    if pre:
        L.append("- 선수 지식: " + ", ".join(pre))
    rel = [f"{state.title(e['source_id'])} {RELATIONS[e['relation_type']]['ko']} {state.title(e['target_id'])}" for e in state.edges_of(c) if e["relation_type"] != "prerequisite_of"][:6]
    if rel:
        L.append("- 연결: " + "; ".join(rel))
    for key, label in (("first_question", "최초 질문"), ("gaps", "지식 공백"), ("misconceptions", "오개념"), ("confirmed", "확인된 이해"), ("next_questions", "다음 질문")):
        if t := n.section(key):
            L.append(f"- {label}: {' '.join(t.split())[:400]}")
    for e in sorted(state.events_of(c), key=lambda e: e["occurred_at"], reverse=True)[:4]:
        L.append(f"- {day(e['occurred_at'])} {EVENT_TYPES[e['event_type']]}: {e['observed_behavior'][:200]}")
    last = (s["points"] or [None])[-1]
    if last:
        L.append(f"- 마지막 평가 ID: {last['assessment_id']}")
    return "\n".join(L) + "\n"
