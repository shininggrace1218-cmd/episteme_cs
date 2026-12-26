"""Obsidian vault: 사용자 편집 흡수(sync), 파생 뷰 재생성(rebuild), 초기 노트 구성."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from importlib import resources

import yaml

from . import ledger, review
from .mastery import LEVELS, STATES
from .notes import HEADING, SECTIONS, Note, links
from .state import DOMAINS, EVENT_TYPES, KNOWLEDGE, NOTES_STATE, RELATIONS, State, domain_name
from .util import EpistemeError, day, dump_json, filename, make_id, now_iso, sha, slugify

HOME = "vault/00_HOME"
STATE_COLOR = {"unknown": 0x9AA7B2, "misconception": 0xC23B22, "learning": 0x7AB6DC, "understood": 0x4796CC, "applied": 0x1D6AA5, "mastered": 0x0C3A66}  # 깊을수록 짙은 색: 웹 지도와 같은 체계
CANVAS_COLOR = {k: f"#{v:06X}" for k, v in STATE_COLOR.items() if k != "unknown"}
SEED_AT = "2026-12-27T00:00:00+09:00"  # 어느 PC에서 초기화해도 공개 내용이 같도록 고정
GUIDE = "<!-- 이 노트의 모든 구역은 직접 고쳐도 됩니다. 고친 구역은 AI가 덮어쓰지 않습니다. 맨 아래 '학습 상태와 연결'만 자동으로 다시 만들어집니다. -->"


# ---------- 노트 만들기 ----------
def unique_rel(reader, folder: str, title: str, alt: str = "") -> str:
    taken = {r.rsplit("/", 1)[-1].casefold() for r in reader.list("vault")}
    names = [filename(title)] + ([filename(f"{title} ({alt})")] if alt else []) + [filename(f"{title} {i}") for i in range(2, 999)]
    for n in names:
        if f"{n}.md".casefold() not in taken:
            return f"{folder}/{n}.md"
    raise EpistemeError("노트 이름을 정할 수 없습니다.")


def new_concept(reader, cid: str, title: str, *, slug: str, title_en="", aliases=(), domain="general", tags=(), description="", sections=None, origin="import", at=None) -> Note:
    at = at or now_iso(reader.tz)
    domain = domain if domain in DOMAINS else "general"
    rel = unique_rel(reader, f"{KNOWLEDGE}/{filename(domain_name(domain))}", title, title_en)
    note = Note(rel, {
        "id": cid, "slug": slug, "title": title, "title_en": title_en or "", "aliases": list(aliases), "domain": domain, "tags": ["state/unknown", *tags],
        "description": description, "visibility": "private", "prerequisites": [], "related": [], "level": "U", "score": None, "coverage": 0, "confidence": None,
        "last_verified": None, "next_review": None, "review_needed": False, "origin": origin, "created_at": at, "updated_at": at, "schema_version": "1.0",
    }, GUIDE + "\n\n")
    for key, _, opt in SECTIONS:
        note.set_section(key, (sections or {}).get(key, ""))
    return note


def new_slug(state: State, title_en: str, title: str) -> str:
    used = {str(n.meta.get("slug")) for n in state.notes.values()} | {c[2:] for c in state.notes}
    base = slugify(title_en or title, title)
    slug, i = base, 2
    while slug in used:
        slug, i = f"{base}-{i}", i + 1
    return slug


def checks_markdown(checks) -> str:
    return "\n\n".join(f"**[{c['t']}]** {c['q']}\n\n> [!answer]- 정답\n> {c['a']}" for c in checks)


def seed_documents() -> list[dict]:
    root = resources.files("episteme") / "seed"
    return [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(root.iterdir(), key=lambda p: p.name) if p.name.endswith(".yaml")]


def seed_records(at: str) -> tuple[list[dict], list[dict]]:
    concepts, edges = [], []
    for doc in seed_documents():
        for c in doc["concepts"]:
            sec = {k: c[k] for k in ("definition", "why", "mechanism", "example", "limits")}
            sec["checks"] = checks_markdown(c["checks"])
            sec["sources"] = "\n".join("- [{}]({})".format(*[x.strip() for x in s.split(" | ")]) for s in c.get("sources", [])) or "- AI가 작성한 일반 설명입니다. 중요한 내용은 공식 문서로 확인하세요."
            concepts.append({"id": "c-" + c["slug"], "slug": c["slug"], "title": c["title"], "title_en": c["en"], "aliases": c["aliases"], "domain": doc["domain"], "description": c["desc"], "sections": sec})
        for s, t, d, why in doc["edges"]:
            edges.append(edge_record("c-" + s, "c-" + d, t, why, at=at, provenance={"origin": "seed"}))
    return concepts, edges


def edge_record(source, target, relation, rationale="", evidence_ids=(), confidence=None, at=None, provenance=None, status="active", revision=1) -> dict:
    if RELATIONS[relation].get("symmetric") and source > target:
        source, target = target, source
    return {"edge_id": make_id("r", source, relation, target), "source_id": source, "target_id": target, "relation_type": relation,
            "direction": "none" if RELATIONS[relation].get("symmetric") else "source_to_target", "rationale": rationale, "evidence_ids": list(evidence_ids),
            "confidence": confidence, "visibility": "private", "status": status, "revision": revision, "created_at": at, "provenance": provenance or {}}


def install_seed(tx) -> int:
    from .publish import approve_seed

    concepts, edges = seed_records(SEED_AT)
    state = State(tx)
    for c in concepts:
        if c["id"] in state.notes:
            continue
        note = new_concept(tx, c["id"], c["title"], slug=c["slug"], title_en=c["title_en"], aliases=c["aliases"], domain=c["domain"], description=c["description"], sections=c["sections"], origin="seed", at=SEED_AT)
        note.meta["visibility"] = "public"
        tx.write(note.rel, note.text())
    ledger.append(tx, "edges", *[e for e in edges if e["edge_id"] not in state.edges])
    remember_ai_sections(tx, State(tx))
    approve_seed(tx, State(tx))
    return len(concepts)


# ---------- 사용자 편집 보호 ----------
def remember_ai_sections(tx, state, only: dict[str, set] | None = None):
    """AI(또는 seed)가 마지막으로 쓴 구역의 해시. 현재 내용과 다르면 사용자가 고친 것이다."""
    ns = state.notes_state
    for cid, note in state.notes.items():
        if only is not None and cid not in only:
            continue
        rec = ns["concepts"].setdefault(cid, {})
        secs = rec.setdefault("ai", {})
        for k, v in note.sections().items():
            if only is None or k in only[cid]:
                secs[k] = sha(v)[:16]
    tx.write(NOTES_STATE, dump_json(ns))


def user_owned(state, cid: str, key: str) -> bool:
    """비어 있거나 AI가 쓴 그대로면 False. 그 외에는 사용자의 글로 본다."""
    text = state.notes[cid].section(key)
    if not text:
        return False
    return state.notes_state["concepts"].get(cid, {}).get("ai", {}).get(key) != sha(text)[:16]


def edited_sections(state, cid: str) -> list[str]:
    return [k for k, v in state.notes[cid].sections().items() if v and user_owned(state, cid, k)]


# ---------- sync ----------
def sync(tx) -> list[str]:
    """Obsidian에서 바뀐 내용을 흡수한다: 새 노트에 ID 부여, 속성의 선수/관련 링크 변경을 관계 원장에 기록."""
    state, messages = State(tx), []
    guard(state)
    at = now_iso(tx.tz)
    for note in state.unidentified:
        title = str(note.meta.get("title") or note.rel.rsplit("/", 1)[-1][:-3])
        slug = new_slug(state, str(note.meta.get("title_en") or ""), title)
        folder = note.rel.split("/")[2] if note.rel.count("/") >= 3 else ""
        domain = next((k for k, v in DOMAINS.items() if v["ko"] == folder), "general")
        base = {"id": "c-" + slug, "slug": slug, "title": title, "title_en": "", "aliases": [], "domain": domain, "tags": ["state/unknown"], "description": "", "visibility": "private",
                "prerequisites": [], "related": [], "level": "U", "origin": "user", "created_at": at, "updated_at": at, "schema_version": "1.0"}
        given = {k: v for k, v in note.meta.items() if v not in (None, "")}
        note.meta = {**base, **given}
        if "state/unknown" not in _list(note.meta.get("tags")):
            note.meta["tags"] = ["state/unknown", *_list(note.meta.get("tags"))]
        tx.write(note.rel, note.text())
        messages.append(f"새 노트를 등록했습니다: {title}")
        state.notes["c-" + slug] = note
    if state.unidentified:
        state = State(tx)
    changes = []
    for cid, note in state.notes.items():
        seen = state.notes_state["concepts"].get(cid, {})
        for field in ("prerequisites", "related"):
            current = {x for x in (_link_id(state, v) for v in _list(note.meta.get(field))) if x and x != cid}
            before = set(seen.get(field, []))
            if field not in seen and not current:
                continue
            for other in current - before:
                rel = ("prerequisite_of", other, cid) if field == "prerequisites" else ("related_to", cid, other)
                if field == "related" and any({e["source_id"], e["target_id"]} == {cid, other} and e["relation_type"] != "prerequisite_of" for e in state.edges_of(cid)):
                    continue
                rec = edge_record(rel[1], rel[2], rel[0], "Obsidian 속성에서 직접 추가", at=at, provenance={"origin": "user_edit"})
                if rec["edge_id"] not in state.edges:
                    changes.append(rec)
                    messages.append(f"관계 추가: {state.title(rel[1])} → {state.title(rel[2])}")
            for other in before - current:
                for e in state.edges_of(cid):
                    hit = (e["relation_type"] == "prerequisite_of" and e["source_id"] == other and e["target_id"] == cid) if field == "prerequisites" \
                        else (e["relation_type"] != "prerequisite_of" and {e["source_id"], e["target_id"]} == {cid, other})
                    if hit and other in state.notes:
                        changes.append({**_clean(e), "status": "retracted", "revision": e.get("revision", 1) + 1, "provenance": {"origin": "user_edit"}})
                        messages.append(f"관계 해제: {state.title(e['source_id'])} → {state.title(e['target_id'])}")
    unique = {r["edge_id"] + r["status"]: r for r in changes}
    ledger.append(tx, "edges", *unique.values())
    return messages


def _clean(e):
    return {k: v for k, v in e.items() if k not in ("recorded_at", "first_recorded_at", "_chain")}


def _list(v) -> list:
    return v if isinstance(v, list) else [] if v in (None, "") else [v]


def _link_id(state, value):
    found = links(str(value))
    return state.resolve(found[0][0].rsplit("/", 1)[-1] if found else str(value))


def guard(state):
    if state.problems:
        raise EpistemeError("먼저 고쳐야 할 노트가 있습니다. 아무것도 바꾸지 않았습니다.", state.problems[0]["hint"], state.problems)


# ---------- rebuild ----------
def rebuild(tx, now: datetime | None = None) -> dict:
    """모든 파생 뷰를 다시 만든다. 사용자가 자동 블록 안을 고쳤다면 그 블록은 남겨 두고 충돌로 보고한다."""
    messages = sync(tx)
    state = State(tx)
    now = now or datetime.now(timezone.utc)
    conflicts: list[dict] = []
    ns = state.notes_state

    for cid, note in state.notes.items():
        s = state.summary(cid, now=now)
        need = state.review_needed(cid, now)
        pre = state.prerequisites(cid)
        rel = sorted({(e["target_id"] if e["source_id"] == cid else e["source_id"]) for e in state.edges_of(cid) if e["relation_type"] != "prerequisite_of"} & set(state.notes), key=state.title)
        before = note.text()
        m = note.meta
        m["tags"] = [f"state/{s['state']}"] + (["review/needed"] if need else []) + [t for t in _list(m.get("tags")) if not str(t).startswith(("state/", "review/"))]
        m["prerequisites"] = [f"[[{state.stem(p)}]]" for p in sorted(pre, key=state.title)]
        m["related"] = [f"[[{state.stem(p)}]]" for p in rel]
        m.update(level=s["level"], score=round(s["score"]) if s["score"] is not None else None, coverage=round(s["coverage"], 2),
                 confidence=s["confidence"], last_verified=day(s["last_verified"]) or None, next_review=day(s["review_due"]) or None, review_needed=need)
        if not note.set_auto("status", status_block(state, cid, s, now), "학습 상태와 연결"):
            conflicts.append(_auto_conflict(note.rel, "status"))
        if note.text() != before:
            tx.write(note.rel, note.text())
        ns["concepts"].setdefault(cid, {}).update(prerequisites=sorted(pre), related=sorted(rel), rel=note.rel)
    for gone in set(ns["concepts"]) - set(state.notes):
        messages.append(f"노트가 사라졌습니다: {ns['concepts'][gone].get('rel', gone)} (평가 기록은 원장에 남아 있습니다)")
        ns["concepts"].pop(gone)
    tx.write(NOTES_STATE, dump_json(ns))

    def page(rel, title, blocks, tail="## 나의 메모\n\n"):
        text = tx.read_text(rel)
        note = Note.parse(rel, text) if text else Note(rel, {"title": title, "type": "generated-view"}, f"# {title}\n\n{tail}")
        body_tail = None
        if not text:  # 메모 구역은 항상 맨 아래에 둔다
            note.body, body_tail = f"# {title}\n", tail
        for name, heading, content in blocks:
            if not note.set_auto(name, content, heading):
                conflicts.append(_auto_conflict(rel, name))
        if body_tail:
            note.body = note.body.rstrip("\n") + "\n\n" + body_tail
        tx.write(rel, note.text())

    queue = review.queue(state, now)
    due = [q for q in queue if q["is_due"]]
    page(f"{HOME}/START_HERE.md", "EPISTEME 시작 화면", home_blocks(state, queue, now))
    depths = state.depths()
    by_domain: dict[str, list[str]] = {}
    for cid, n in state.notes.items():
        by_domain.setdefault(n.meta.get("domain") or "general", []).append(cid)
    for dom, ids in sorted(by_domain.items()):
        ids.sort(key=lambda c: (depths[c], state.title(c)))
        name = domain_name(dom)
        page(f"{HOME}/MOC {filename(name)}.md", f"{name} 지식 지도", moc_blocks(state, ids, depths))
        rel = f"{HOME}/{filename(name)} 지도.canvas"
        tx.write(rel, canvas(state, ids, depths, tx.read_text(rel)))
        page(f"vault/05_TEXTBOOKS/{filename(name)} 교과서.md", f"{name} 개인 교과서", textbook_blocks(state, ids, depths), "## 머리말과 나의 메모\n\n")
    page(f"{HOME}/선수 지식 트리.md", "선수 지식 트리", [("tree", None, prereq_tree(state, depths))])
    page("vault/02_QUESTIONS/미해결 질문.md", "미해결 질문", [("questions", None, question_block(state))])
    page("vault/04_REVIEWS/복습 대기.md", "복습 대기", [("queue", None, review_block(state, queue, due))])
    page("vault/07_LEARNER_PROFILE/학습자 프로필.md", "학습자 프로필", [("profile", None, profile_block(state))])
    days: dict[str, list] = {}
    for e in state.events:
        days.setdefault(day(e["occurred_at"]), []).append(e)
    for d, evs in days.items():
        page(f"vault/03_LEARNING_LOG/{d}.md", f"{d} 학습 기록", [("log", None, log_block(state, evs))])
    if tx.read_text(f"{HOME}/전체 개념.base") is None:
        tx.write(f"{HOME}/전체 개념.base", BASE)
    if tx.read_text("vault/.obsidian/graph.json") is None:
        tx.write("vault/.obsidian/graph.json", graph_settings())
    tx.write(".episteme/auto_conflicts.json", dump_json(conflicts))
    return {"messages": messages, "auto_conflicts": conflicts, "concepts": len(state.notes)}


def _auto_conflict(rel, name):
    return {"file": rel, "block": name, "message": "자동 블록 안의 글이 직접 수정되어 갱신하지 않았습니다."}


def resolve_auto_conflict(tx, rel: str, name: str, choice: str):
    text = tx.read_text(rel)
    note = Note.parse(rel, text or "")
    body = note.autos().get(name)
    if not body:
        raise EpistemeError("해당 자동 블록을 찾을 수 없습니다.")
    if choice == "keep":  # 내 글을 '나의 메모'로 옮기고 블록은 다시 자동으로
        mine = note.section("my_notes")
        note.set_section("my_notes", (mine + "\n\n" if mine else "") + body[0].strip())
    elif choice != "regenerate":
        raise EpistemeError("선택지는 keep 또는 regenerate입니다.")
    note.set_auto(name, "_다시 만드는 중_", force=True)
    tx.write(rel, note.text())


# ---------- 블록 내용 ----------
def fmt_score(s) -> str:
    if s["score"] is not None:
        return f"{round(s['score'])} / 100" + (" (잠정)" if s["status"] == "provisional" else "")
    if s["provisional"] is not None:
        return f"잠정 {round(s['provisional'])} (확인 범위 부족으로 종합 점수 없음)"
    return "미확인"


def pct(v) -> str:
    return "—" if v is None else f"{round(v * 100)}%"


def status_block(state, cid, s, now) -> str:
    L = ["| 항목 | 값 |", "|---|---|", f"| 단계 | {s['level']} {LEVELS[s['level']]} |", f"| AI 추정 이해도 | {fmt_score(s)} |", f"| 확인 범위(coverage) | {pct(s['coverage'])} |",
         f"| 신뢰도(confidence) | {pct(s['confidence'])} |", f"| 마지막 검증 | {day(s['last_verified']) or '없음'} |", f"| 다음 복습 | {day(s['review_due']) or '—'} |"]
    if s["peak"]:
        L.append(f"| 비교 가능한 최고값 | {round(s['peak']['score'])} ({day(s['peak']['at'])}) |")
    if s["points"]:
        L.append(f"| 독립 근거 / 전체 근거 | {s['independent_evidence']} / {s['total_evidence']} |")
        L += ["", "| 평가 항목 | 점수 |", "|---|---|"]
        L += [f"| {d['label_ko']} | {round(v) if (v := s['dimensions'][d['key']]) is not None else '미확인'} |" for d in state.rubric["dimensions"]]
        L += ["", "**평가 이력**", ""]
        for p in reversed(s["points"][-8:]):
            change = f", 변화 {p['delta']:+g}" + ("" if p["comparable_with_previous"] else " (평가 범위가 달라 직접 비교 주의)") if p["delta"] is not None else ""
            L.append(f"- {day(p['assessed_at'])} · {p['level']} · {fmt_score(p)}{change}" + (f" — {p['explanation']}" if p["explanation"] else ""))
    edges = state.edges_of(cid)
    if edges:
        L += ["", "**연결**", ""]
        for e in edges:
            a, b = e["source_id"], e["target_id"]
            if a in state.notes and b in state.notes:
                L.append(f"- {state.wikilink(a)} → {RELATIONS[e['relation_type']]['ko']} → {state.wikilink(b)}" + (f" · {e['rationale']}" if e["rationale"] else ""))
    evs = state.events_of(cid)
    if evs:
        L += ["", "**최근 학습 사건**", ""]
        L += [f"- {day(e['occurred_at'])} {EVENT_TYPES[e['event_type']]}: {e['observed_behavior']}" for e in sorted(evs, key=lambda e: e["occurred_at"])[-5:][::-1]]
    return "\n".join(L)


def home_blocks(state, queue, now):
    counts: dict[str, int] = {}
    for c in state.notes:
        counts[state.summary(c)["state"]] = counts.get(state.summary(c)["state"], 0) + 1
    due = [q for q in queue if q["is_due"]]
    recent = sorted(state.events, key=lambda e: e["occurred_at"], reverse=True)[:6]
    growth = sorted(state.growth.values(), key=lambda n: str(n.meta.get("date")), reverse=True)[:5]
    open_q = [q for q in state.questions.values() if q["status"] in ("new", "in_progress")]
    nxt = review.next_learning(state, 5)
    doms = sorted({n.meta.get("domain") or "general" for n in state.notes.values()})
    return [
        ("summary", "학습 현황", "| 상태 | 개념 수 |\n|---|---|\n" + "\n".join(f"| {STATES[k]} | {counts.get(k, 0)} |" for k in STATES)
         + f"\n\n복습할 개념 {len(due)}개 → [[복습 대기]] · 미해결 질문 {len(open_q)}개 → [[미해결 질문]] · [[학습자 프로필]] · [[선수 지식 트리]]"),
        ("recent", "최근 학습", "\n".join(f"- [[{day(e['occurred_at'])}]] {EVENT_TYPES[e['event_type']]}: {', '.join(state.wikilink(c) for c in e['concept_ids'] if c in state.notes)}" for e in recent) or "아직 학습 기록이 없습니다. ChatGPT에서 공부한 뒤 `오늘 학습 반영해 줘`라고 말해 보세요."),
        ("next", "다음에 공부하기 좋은 개념", "\n".join(f"- {state.wikilink(n['concept_id'])}" + (f" · 먼저 볼 것: {', '.join(n['missing'])}" if n["missing"] else "") for n in nxt) or "—"),
        ("domains", "분야별 목차", "\n".join(f"- [[MOC {filename(domain_name(d))}|{domain_name(d)}]] · [[{filename(domain_name(d))} 지도.canvas|지도]] · [[{filename(domain_name(d))} 교과서|교과서]]" for d in doms)),
        ("growth", "최근 성장 기록", "\n".join(f"- [[{n.rel.rsplit('/', 1)[-1][:-3]}]]" for n in growth) or "아직 성장 기록이 없습니다."),
    ]


def moc_blocks(state, ids, depths):
    L = []
    for d in sorted({depths[c] for c in ids}):
        L += [f"**{d + 1}단계**", ""]
        for c in [c for c in ids if depths[c] == d]:
            s = state.summary(c)
            L.append(f"- {state.wikilink(c)} · {STATES[s['state']]}" + (" · 복습 필요" if state.review_needed(c) else "") + f" — {state.notes[c].meta.get('description') or ''}")
        L.append("")
    return [("map", "선수 지식 순서로 보기", "\n".join(L))]


def prereq_tree(state, depths) -> str:
    L = ["목표 개념(더 이상 다른 개념의 선수가 아닌 것)에서 거꾸로 내려갑니다. 여러 번 나오는 개념은 처음 한 번만 펼칩니다.", ""]
    shown: set[str] = set()

    def walk(c, indent, path):
        pre = sorted(state.prerequisites(c), key=state.title)
        again = c in shown and pre
        L.append("  " * indent + f"- {state.wikilink(c)}" + (" (위에서 펼침)" if again else ""))
        if again:
            return
        shown.add(c)
        for p in pre:
            if p not in path:
                walk(p, indent + 1, path | {c})

    for c in sorted((c for c in state.notes if not state.dependents(c)), key=lambda c: (-depths[c], state.title(c))):
        walk(c, 0, frozenset())
    return "\n".join(L)


def question_block(state) -> str:
    names = {"new": "새 질문", "in_progress": "살펴보는 중", "resolved": "해결", "on_hold": "보류"}
    L = []
    for st in names:
        rows = [q for q in state.questions.values() if q["status"] == st]
        if rows:
            L += [f"**{names[st]}**", ""] + [f"- {q['text']}" + (f" · {', '.join(state.wikilink(c) for c in q['concept_ids'] if c in state.notes)}" if q.get("concept_ids") else "") + (f" · 다음: {q['next_step']}" if q.get("next_step") else "") for q in rows] + [""]
    return "\n".join(L) or "기록된 질문이 없습니다."


def review_block(state, queue, due) -> str:
    if not queue:
        return "아직 평가된 개념이 없어 복습할 것도 없습니다."
    L = ["망각 가능성은 시간에 따른 추정이며 이해도 점수를 깎지 않습니다.", "", "| 개념 | 단계 | 예정일 | 망각 가능성 | 신뢰도 | 이유 |", "|---|---|---|---|---|---|"]
    L += [f"| {state.wikilink(q['concept_id']).replace('|', chr(92) + '|')} | {q['level']} | {day(q['due'])} | {pct(q['forgetting_risk'])} | {pct(q['confidence'])} | {', '.join(q['reasons']) or '—'} |" for q in queue[:50]]
    tasks = [(q, t) for q in (due or queue)[:10] for t in q["tasks"]]
    if tasks:
        L += ["", "**복습 질문** (답을 먼저 적어 본 뒤 정답을 펼치세요)", ""]
        for q, t in tasks:
            L += [f"{state.wikilink(q['concept_id'])} · {review.KINDS.get(t['kind'], t['kind'])}: {t['prompt']}", ""] + (["> [!answer]- 정답", *["> " + x for x in t["answer"].splitlines()], ""] if t.get("answer") else [])
    return "\n".join(L)


PROFILE_LABEL = {"intro": "소개", "background": "배경", "interests": "관심 분야", "goals": "목표", "confirmed_competencies": "확인된 역량", "unverified_areas": "아직 확인되지 않은 영역",
                 "learning_traits": "학습 특성", "recent_changes": "최근 변화", "key_questions": "주요 질문", "priority_gaps": "우선 학습 공백", "preferences": "설명 방식 선호"}
BASIS_LABEL = {"user_stated": "본인이 말함", "observed": "관찰됨", "ai_inferred": "AI 추정"}


def profile_block(state) -> str:
    prof, L = state.profile(), []
    for f, label in PROFILE_LABEL.items():
        v = prof.get(f)
        if not v:
            continue
        L += [f"**{label}**", ""]
        L += [f"- {i['value']} ({BASIS_LABEL.get(i.get('basis'), '근거 미상')})" for i in (v if isinstance(v, list) else [v])] + [""]
    return "\n".join(L) or "아직 비어 있습니다."


def log_block(state, evs) -> str:
    L = []
    for e in sorted(evs, key=lambda e: e["occurred_at"]):
        L += [f"**{EVENT_TYPES[e['event_type']]}** · {', '.join(state.wikilink(c) for c in e['concept_ids'] if c in state.notes) or '개념 미지정'}", "", f"- 관찰: {e['observed_behavior']}"]
        if e.get("interpretation"):
            L.append(f"- AI 해석(추정): {e['interpretation']}")
        L += [f"- AI 도움: {ASSIST.get(e.get('ai_assistance'), '미확인')}", ""]
    return "\n".join(L)


ASSIST = {"none": "없음", "hint": "힌트만", "guided": "단계별 안내", "substantial": "상당 부분", "full": "대부분 AI가 수행", "unknown": "미확인"}


def textbook_blocks(state, ids, depths):
    L = ["개념 노트의 내용을 그대로 끌어와 보여 줍니다. 본문을 고치려면 해당 개념 노트를 고치세요. 인쇄와 PDF는 관리 화면의 '출력'에서 만듭니다.", ""]
    for i, c in enumerate(ids, 1):
        L += [f"### {i}. {state.title(c)}", ""] + [f"![[{state.stem(c)}#{HEADING[k]}]]" for k in ("definition", "why", "mechanism", "example", "limits") if state.notes[c].section(k)] + [""]
    return [("book", "본문", "\n".join(L))]


def canvas(state, ids, depths, existing: str | None) -> str:
    """선수 지식 깊이로 배치한다. 사용자가 옮긴 위치와 직접 추가한 카드는 유지한다."""
    old = json.loads(existing) if existing else {"nodes": [], "edges": []}
    kept = {n["id"]: n for n in old.get("nodes", [])}
    levels: dict[int, list[str]] = {}
    for c in ids:
        levels.setdefault(depths[c], []).append(c)
    nodes, inset = [], set(ids)
    for col, d in enumerate(sorted(levels)):
        for row, c in enumerate(levels[d]):
            nid = "ep-" + c
            pos = {k: kept[nid][k] for k in ("x", "y", "width", "height")} if nid in kept else {"x": col * 460, "y": row * 170, "width": 320, "height": 110}
            node = {"id": nid, "type": "file", "file": state.notes[c].rel.removeprefix("vault/"), "subpath": "#" + HEADING["definition"], **pos}
            if color := CANVAS_COLOR.get(state.summary(c)["state"]):
                node["color"] = color
            nodes.append(node)
    edges = [{"id": "ep-" + e["edge_id"], "fromNode": "ep-" + e["source_id"], "fromSide": "right", "toNode": "ep-" + e["target_id"], "toSide": "left", "label": RELATIONS[e["relation_type"]]["ko"]}
             for e in sorted(state.edges.values(), key=lambda e: e["edge_id"]) if e["source_id"] in inset and e["target_id"] in inset]
    nodes += [n for n in old.get("nodes", []) if not n["id"].startswith("ep-")]
    have = {n["id"] for n in nodes}
    edges += [e for e in old.get("edges", []) if not e["id"].startswith("ep-") and e["fromNode"] in have and e["toNode"] in have]
    return json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False, indent=1) + "\n"


BASE = """filters:
  and:
    - file.inFolder("01_KNOWLEDGE")
properties:
  note.title_en:
    displayName: 영문
  note.domain:
    displayName: 분야
  note.level:
    displayName: 단계
  note.score:
    displayName: AI 추정 이해도
  note.coverage:
    displayName: 확인 범위
  note.confidence:
    displayName: 신뢰도
  note.last_verified:
    displayName: 마지막 검증
  note.next_review:
    displayName: 다음 복습
views:
  - type: table
    name: 전체
    order: [file.name, note.title_en, note.domain, note.level, note.score, note.coverage, note.confidence, note.last_verified, note.next_review]
  - type: table
    name: 복습 필요
    filters:
      and:
        - review_needed == true
    order: [file.name, note.level, note.score, note.confidence, note.next_review]
  - type: table
    name: 단계별
    groupBy:
      property: note.level
      direction: ASC
    order: [file.name, note.level, note.domain, note.score, note.last_verified]
"""


def graph_settings() -> str:
    groups = [{"query": "tag:#review/needed", "color": {"a": 1, "rgb": 0xB01E6E}}] + [{"query": f"tag:#state/{k}", "color": {"a": 1, "rgb": v}} for k, v in STATE_COLOR.items()]
    return dump_json({"search": "path:01_KNOWLEDGE", "showTags": False, "showAttachments": False, "hideUnresolved": True, "showOrphans": True, "colorGroups": groups, "showArrow": True, "textFadeMultiplier": -0.5, "nodeSizeMultiplier": 1.2})


def rename_concept(tx, cid: str, title: str) -> str:
    """표시 이름과 파일 이름을 함께 바꾸고, vault 안의 링크를 갱신한다. ID는 바뀌지 않는다."""
    from .notes import LINK_RE, outside_code

    state = State(tx)
    guard(state)
    if cid not in state.notes:
        raise EpistemeError("없는 개념입니다.")
    if not title.strip():
        raise EpistemeError("이름을 입력하세요.")
    note = state.notes[cid]
    old = state.stem(cid)
    if filename(title) != old:
        rel = unique_rel(tx, note.rel.rsplit("/", 1)[0], title, str(note.meta.get("title_en") or ""))
        tx.delete(note.rel)
        note.rel = rel
    if note.meta.get("title") != title and norm_alias(note, note.meta.get("title")):
        note.meta["aliases"] = [*_list(note.meta.get("aliases")), note.meta["title"]]
    note.meta["title"], note.meta["updated_at"] = title, now_iso(tx.tz)
    tx.write(note.rel, note.text())
    new = note.rel.rsplit("/", 1)[-1][:-3]
    if new != old:
        def sub(m):
            target = m.group(1).strip()
            if target.rsplit("/", 1)[-1].casefold() != old.casefold():
                return m.group(0)
            return f"[[{new}{m.group(2) or ''}" + (f"|{m.group(3)}" if m.group(3) is not None else "") + "]]"
        for rel in tx.list("vault", ".md"):
            text = tx.read_text(rel)
            fixed = outside_code(text, lambda t: LINK_RE.sub(sub, t))
            if fixed != text:
                n = Note.parse(rel, fixed)
                for name, (body, _) in n.autos().items():  # 자동 블록 해시도 함께 갱신
                    n.set_auto(name, body, force=True)
                tx.write(rel, n.text() if n.meta else fixed)
    return note.rel


def norm_alias(note, name) -> bool:
    from .util import norm
    return bool(name) and norm(name) not in {norm(a) for a in _list(note.meta.get("aliases"))}
