"""공개 경계. 승인한 스냅샷만 허용 목록 방식으로 공개 자료(projection)가 된다.

원칙: 비공개 상태에서 '빼는' 것이 아니라, 승인 원장에 있는 것만 '넣는다'.
승인 뒤 원본이 바뀌면 이전 승인본이 그대로 공개되고, 바뀐 내용은 다시 승인해야 한다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import jsonschema

from . import SCHEMA_VERSION, ledger, vault
from .notes import HEADING, LINK_RE, PERSONAL, PRIVATE, Note, outside_code, strip_auto
from .scan import scan_text
from .state import RELATIONS, State
from .util import REPO_ROOT, EpistemeError, canonical, day, dump_json, load_json, make_id, now_iso, sha
from .workspace import Workspace, inside

KINDS = {"concept": "개념 노트", "mastery": "이해도 이력", "edge": "관계", "event": "학습 사건", "evidence": "근거 요약", "question": "질문", "growth": "성장 기록",
         "competency": "역량", "project": "프로젝트", "profile": "공개 프로필"}
OUT_DIRS = ("public-content", "public-data")
LICENSE_NOTE = "CC BY-NC-ND 4.0 (콘텐츠), MIT (코드)"
LIMITS = "모든 이해도는 AI가 대화와 산출물을 근거로 추정한 값이다. 공인 자격, 심리 측정, 채용 적합도가 아니다. null은 0점이 아니라 미확인이다."
NOTICE = "공개하면 누구나 복제할 수 있고, 나중에 내려도 Git 이력과 다른 사람의 사본에는 남을 수 있습니다. 자동 검사는 흔한 형태만 찾으며 기밀 여부를 완전히 판단하지 못합니다."


# ---------- 항목별 공개 스냅샷 (필드를 하나씩 지정한다) ----------
def snapshot(state: State, kind: str, item: str, include=None, overrides=None) -> dict:
    o = overrides or {}
    if kind == "concept":
        n = _need(state.notes, item)
        secs = n.sections()
        chosen = [k for k in secs if k in HEADING and k not in PRIVATE and secs[k] and (k in include if include is not None else k not in PERSONAL)]
        m = n.meta
        return {"id": item, "slug": m["slug"], "title": m["title"], "title_en": m.get("title_en") or None, "aliases": m.get("aliases") or [], "domain": m.get("domain") or "general",
                "tags": [t for t in m.get("tags") or [] if not str(t).startswith(("state/", "review/"))], "description": m.get("description") or "", "origin": m.get("origin"),
                "created_at": str(m.get("created_at") or ""), "updated_at": str(m.get("updated_at") or ""), "sections": {k: strip_auto(secs[k]).strip() for k in HEADING if k in chosen}}
    if kind == "mastery":
        s = state.summary(_need(state.notes, item) and item)
        if not s["points"]:
            raise EpistemeError("평가 기록이 없는 개념입니다.")
        show = bool(include and "explanation" in include)
        used = {a["assessment_id"]: a for a in state.assessments_of(item) if a.get("record") != "status"}
        pts = []
        for p in s["points"]:
            a = used[p["assessment_id"]]
            ids = sorted({*a.get("evidence_ids", []), *(i for d in a["dimensions"].values() for i in d["evidence_ids"])})
            pts.append({"assessment_id": p["assessment_id"], "concept_id": item, "assessed_at": p["assessed_at"], "recorded_at": p["recorded_at"], "rubric_version": p["rubric_version"], "score": p["score"], "provisional": p["provisional"],
                        "coverage": p["coverage"], "confidence": p["confidence"], "status": p["status"], "level": p["level"], "dimensions": p["dimensions"], "delta": p["delta"], "comparable_with_previous": p["comparable_with_previous"],
                        "capped": sorted(p["capped"]), "assessor": {"type": p["assessor"].get("type", "ai"), "model": p["assessor"].get("model") or "unknown"}, "human_reviewed": p["human_reviewed"], "evidence_ids": ids, "explanation": p["explanation"] if show else None})
        fixes = [{"assessment_id": a["target_id"], "action": a["action"], "recorded_at": a["recorded_at"]} for a in state.assessments_of(item) if a.get("record") == "status" and a["action"] in ("supersede", "reject")]
        fixes += [{"assessment_id": a["supersedes"], "action": "supersede", "replaced_by": a["assessment_id"], "recorded_at": a["recorded_at"]} for a in used.values() if a.get("supersedes")]
        return {"concept_id": item, "level": s["level"], "active_misconception": s["active_misconception"], "peak": s["peak"], "review_due": s["review_due"], "independent_evidence": s["independent_evidence"], "total_evidence": s["total_evidence"],
                "implementation_experience": s["implementation_experience"], "independent_application": s["independent_application"], "points": pts, "corrections": fixes}
    if kind == "edge":
        e = _need(state.edges, item)
        return {"edge_id": item, "source_id": e["source_id"], "target_id": e["target_id"], "relation_type": e["relation_type"], "direction": e["direction"], "rationale": e["rationale"], "evidence_ids": e["evidence_ids"], "confidence": e["confidence"], "created_at": e["created_at"]}
    if kind == "event":
        e = _need({x["event_id"]: x for x in state.events}, item)
        return {"event_id": item, "event_type": e["event_type"], "occurred_at": e["occurred_at"], "recorded_at": e["recorded_at"], "concept_ids": e["concept_ids"], "summary": o.get("public_summary") or e.get("public_summary"), "ai_assistance": e["ai_assistance"],
                "outcome": e.get("outcome"), "evidence_ids": e["evidence_ids"], "competency_ids": e.get("competency_ids", []), "corrects_event_id": e.get("corrects_event_id"), "assessor": e.get("assessor") or {"type": "unknown", "model": "unknown"}}
    if kind == "evidence":
        e = _need(state.evidence, item)
        text = o.get("public_summary") or e.get("public_summary")
        if not text:
            raise EpistemeError("공개용 요약을 먼저 적어야 합니다. 원문은 공개되지 않습니다.")
        return {"evidence_id": item, "kind": e["kind"], "demonstrates": e["demonstrates"], "polarity": e["polarity"], "occurred_at": e["occurred_at"], "summary": text, "summary_note": "공개용 요약이며 원문 인용이 아님", "ai_assistance": e["ai_assistance"],
                "verification_status": e["verification_status"], "concept_ids": e["concept_ids"], "provenance": {"origin": e.get("provenance", {}).get("origin"), "assessor_model": (e.get("provenance", {}).get("session") or {}).get("model") or "unknown", "original": "private"}}
    if kind == "question":
        q = _need(state.questions, item)
        return {"question_id": item, **{k: q.get(k) for k in ("text", "status", "importance", "concept_ids", "prerequisite_ids", "next_step", "asked_at")}}
    if kind == "growth":
        n = _need(state.growth, item)
        m = n.meta
        original = state.reader.read_text(f"archive/ai_originals/{item}.md")
        edited = original is not None and original.strip() != strip_auto(n.body).strip()
        return {"id": item, "slug": f"{day(m['date'])}-{item[2:8]}", "kind": m["kind"], "title": m["title"], "date": day(m["date"]), "period_start": m.get("period_start"), "period_end": m.get("period_end"), "body": strip_auto(n.body).strip(),
                "concept_ids": m.get("concepts") or [], "evidence_ids": m.get("evidence_ids") or [], "uncertainties": m.get("uncertainties") or [], "authored_by": m.get("authored_by", "ai"), "user_edited": edited, "review_status": "user_reviewed"}
    if kind == "competency":
        c = _need(state.competencies, item)
        return {"competency_id": item, **{k: c.get(k) for k in ("name", "name_en", "description", "concept_ids", "evidence_ids", "independence", "last_verified_at", "basis")}}
    if kind == "project":
        p = _need(state.projects, item)
        return {"project_id": item, **{k: p.get(k) for k in ("name", "problem", "role", "performed", "ai_assistance", "ai_contribution", "result", "limits", "links", "concept_ids", "evidence_ids", "period")}}
    if kind == "profile":
        prof = state.profile()
        fields = [f for f in vault.PROFILE_LABEL if f in prof and f in (include or [])]
        if not fields:
            raise EpistemeError("공개할 프로필 항목을 하나 이상 고르세요.")
        return {f: ([{"value": i["value"], "basis": i.get("basis")} for i in prof[f]] if isinstance(prof[f], list) else {"value": prof[f]["value"], "basis": prof[f].get("basis")}) for f in fields}
    raise EpistemeError(f"알 수 없는 종류입니다: {kind}")


def _need(d, k):
    if k not in d:
        raise EpistemeError(f"항목을 찾을 수 없습니다: {k}")
    return d[k]


# ---------- 승인 원장 ----------
def approved(state: State) -> dict[tuple, dict]:
    out = {}
    for a in state.approvals:
        key = (a["kind"], a["item_id"])
        if a["action"] == "approve":
            out[key] = a
        else:
            out.pop(key, None)
    return out


def _approval(kind, item, snap, include=None, overrides=None, basis="user"):
    return {"approval_id": make_id("ap", kind, item, sha(snap)), "action": "approve", "kind": kind, "item_id": item, "content_hash": sha(snap), "include": include, "overrides": overrides or {}, "basis": basis, "snapshot": snap}


def approve_seed(tx, state):
    """기본 제공 노트는 이미 공개 저장소에 있는 일반 설명이므로 공개 상태로 시작한다. 고치면 다시 승인해야 한다."""
    rows = [_approval("concept", c, snapshot(state, "concept", c), basis="builtin_seed") for c, n in state.notes.items() if n.meta.get("origin") == "seed"]
    rows += [_approval("edge", e, snapshot(state, "edge", e), basis="builtin_seed") for e, r in state.edges.items() if r.get("provenance", {}).get("origin") == "seed"]
    ledger.append(tx, "approvals", *rows)


def item_ids(state: State):
    yield from (("concept", c) for c in state.notes)
    yield from (("mastery", c) for c in state.notes if state.summary(c)["points"])
    yield from (("edge", e) for e in state.edges)
    yield from (("event", e["event_id"]) for e in state.events)
    yield from (("evidence", e) for e in state.evidence)
    yield from (("question", q) for q in state.questions)
    yield from (("growth", g) for g in state.growth)
    yield from (("competency", c) for c in state.competencies)
    yield from (("project", p) for p in state.projects)
    if state.profile():
        yield ("profile", "profile")


def label(state, kind, item) -> str:
    if kind in ("concept", "mastery"):
        return state.title(item)
    if kind == "edge":
        e = state.edges[item]
        return f"{state.title(e['source_id'])} → {RELATIONS[e['relation_type']]['ko']} → {state.title(e['target_id'])}"
    if kind == "event":
        e = next(x for x in state.events if x["event_id"] == item)
        return e["observed_behavior"][:100]
    if kind == "evidence":
        return state.evidence[item]["content"][:100]
    if kind == "question":
        return state.questions[item]["text"]
    if kind == "growth":
        return state.growth[item].meta["title"]
    return {"competency": state.competencies, "project": state.projects}[kind][item]["name"] if kind != "profile" else "공개 프로필"


def candidates(state: State, include_unchanged: bool = True) -> list[dict]:
    ok, out = approved(state), []
    terms = state.config.get("sensitive_terms", [])
    for kind, item in item_ids(state):
        a = ok.get((kind, item))
        row = {"kind": kind, "kind_label": KINDS[kind], "item_id": item, "title": label(state, kind, item), "status": "private", "problem": None, "findings": []}
        try:
            snap = snapshot(state, kind, item, a["include"] if a else (list(vault.PROFILE_LABEL) if kind == "profile" else None), a["overrides"] if a else None)
            row["findings"] = scan_text(canonical(snap).replace("\\\\", "\\"), KINDS[kind], terms)
            if a:
                row["status"] = "published" if sha(snap) == a["content_hash"] else "changed"
        except EpistemeError as e:
            row["problem"] = e.message
            if a:
                row["status"] = "changed"
        if kind in ("edge", "event", "evidence", "question", "mastery"):
            linked = [state.edges[item]["source_id"], state.edges[item]["target_id"]] if kind == "edge" else [item] if kind == "mastery" else (state.evidence[item]["concept_ids"] if kind == "evidence" else state.questions[item]["concept_ids"] if kind == "question" else next(x for x in state.events if x["event_id"] == item)["concept_ids"])
            row["needs"] = [state.title(c) for c in linked if ("concept", c) not in ok]
        if include_unchanged or row["status"] != "published":
            out.append(row)
    live = set(item_ids(state))
    for (kind, item), a in ok.items():
        if (kind, item) not in live:
            out.append({"kind": kind, "kind_label": KINDS[kind], "item_id": item, "title": str(a["snapshot"].get("title") or a["snapshot"].get("name") or item), "status": "source_missing", "problem": "원본이 사라졌거나 해제되었습니다. 공개를 유지하거나 내릴 수 있습니다.", "findings": []})
    return out


def approve(ws: Workspace, items: list[dict], acknowledged: bool) -> list[dict]:
    """items: [{kind, item_id, include?, overrides?, content_hash?}]"""
    if not acknowledged:
        raise EpistemeError("공개 안내를 확인해야 승인할 수 있습니다.", NOTICE)
    with ws.transaction("approve") as tx:
        state = State(tx)
        vault.guard(state)
        rows = []
        for it in items:
            snap = snapshot(state, it["kind"], it["item_id"], it.get("include"), it.get("overrides"))
            if it.get("content_hash") and it["content_hash"] != sha(snap):
                raise EpistemeError(f"확인한 뒤 내용이 바뀌었습니다: {label(state, it['kind'], it['item_id'])}", "새로 고친 뒤 다시 확인하세요.")
            bad = [f for f in scan_text(_plain(snap), label(state, it["kind"], it["item_id"]), ws.config.get("sensitive_terms", [])) if f["severity"] == "block"]
            if bad:
                raise EpistemeError("공개할 수 없는 정보가 발견되었습니다.", "해당 부분을 지우거나 바꾼 뒤 다시 승인하세요.", bad)
            rows.append(_approval(it["kind"], it["item_id"], snap, it.get("include"), it.get("overrides")))
            if it["kind"] == "growth":
                n = state.growth[it["item_id"]]
                n.meta["review_status"], n.meta["visibility"] = "user_reviewed", "public"
                tx.write(n.rel, n.text())
            if it["kind"] == "concept":
                n = state.notes[it["item_id"]]
                n.meta["visibility"] = "public"
                tx.write(n.rel, n.text())
        ledger.append(tx, "approvals", *rows)
    return rows


def _plain(snap) -> str:
    out = []

    def walk(v):
        if isinstance(v, dict):
            [walk(x) for x in v.values()]
        elif isinstance(v, list):
            [walk(x) for x in v]
        elif isinstance(v, str):
            out.append(v)
    walk(snap)
    return "\n".join(out)


def revoke(ws: Workspace, items: list[dict]):
    with ws.transaction("revoke") as tx:
        state = State(tx)
        ok = approved(state)
        rows = [{"approval_id": make_id("ap", "revoke", i["kind"], i["item_id"], now_iso(ws.tz)), "action": "revoke", "kind": i["kind"], "item_id": i["item_id"]} for i in items if (i["kind"], i["item_id"]) in ok]
        for i in items:
            n = (state.notes if i["kind"] == "concept" else state.growth if i["kind"] == "growth" else {}).get(i["item_id"])
            if n:
                n.meta["visibility"] = "private"
                tx.write(n.rel, n.text())
        ledger.append(tx, "approvals", *rows)
    return len(rows)


# ---------- projection ----------
def project(snaps: dict[str, dict[str, dict]], resolve=None, previous_manifest: dict | None = None, now: str | None = None) -> dict[str, str]:
    """승인 스냅샷 묶음 -> 공개 파일 내용. 승인되지 않은 ID를 가리키는 참조는 모두 떼어 낸다."""
    get = lambda k: snaps.get(k, {})
    concepts, evid, events, comps = get("concept"), get("evidence"), get("event"), get("competency")
    mast = {k: v for k, v in get("mastery").items() if k in concepts}
    keep = lambda ids, pool: [i for i in ids or [] if i in pool]
    by_slug = {c["slug"]: c for c in concepts.values()}
    if len(by_slug) != len(concepts):
        raise EpistemeError("공개 개념의 주소(slug)가 겹칩니다.")

    def public_links(text):
        def sub(m):
            cid = resolve(m.group(1).strip().rsplit("/", 1)[-1]) if resolve else None
            text_label = m.group(3) or m.group(1).strip()
            return f"[[{concepts[cid]['slug']}|{text_label}]]" if cid in concepts else text_label
        return outside_code(text, lambda t: LINK_RE.sub(sub, t))

    files: dict[str, str] = {}
    for c in concepts.values():
        meta = {k: c[k] for k in ("id", "slug", "title", "title_en", "aliases", "domain", "tags", "description", "origin", "created_at", "updated_at")}
        body = "\n\n".join(f"## {HEADING[k]}\n\n{public_links(v)}" for k, v in c["sections"].items()) + "\n"
        files[f"public-content/concepts/{c['slug']}.md"] = Note("", {**meta, "schema_version": SCHEMA_VERSION}, body).text()
    for g in get("growth").values():
        meta = {k: v for k, v in g.items() if k != "body"}
        meta["concept_ids"], meta["evidence_ids"] = keep(g["concept_ids"], concepts), keep(g["evidence_ids"], evid)
        files[f"public-content/growth/{g['slug']}.md"] = Note("", {**meta, "schema_version": SCHEMA_VERSION}, public_links(g["body"]) + "\n").text()

    J = {}
    edges = [{**e, "evidence_ids": keep(e["evidence_ids"], evid)} for e in get("edge").values() if e["source_id"] in concepts and e["target_id"] in concepts]
    edges.sort(key=lambda e: e["edge_id"])

    def current(cid):
        m = mast.get(cid)
        if not m:
            return {"level": "U", "score": None, "provisional": None, "coverage": 0, "confidence": None, "status": "none", "last_verified": None, "review_due": None, "human_reviewed": False}
        p = m["points"][-1]
        return {"level": m["level"], **{k: p[k] for k in ("score", "provisional", "coverage", "confidence", "status")}, "last_verified": p["assessed_at"], "review_due": m["review_due"], "human_reviewed": p["human_reviewed"]}

    order = sorted(concepts.values(), key=lambda c: (c["domain"], c["slug"]))
    J["knowledge_index.json"] = {"concepts": [{**{k: c[k] for k in ("id", "slug", "title", "title_en", "aliases", "domain", "description", "updated_at")}, "assessment": current(c["id"])} for c in order]}
    J["knowledge_graph.json"] = {"nodes": [{"id": c["id"], "slug": c["slug"], "title": c["title"], "title_en": c["title_en"], "domain": c["domain"], "assessment": current(c["id"]),
                                            "evidence_ids": sorted({i for p in mast.get(c["id"], {"points": []})["points"] for i in keep(p["evidence_ids"], evid)}),
                                            **({k: mast[c["id"]][k] for k in ("peak", "active_misconception", "independent_evidence", "total_evidence", "implementation_experience", "independent_application")} if c["id"] in mast else {})} for c in order],
                                 "edges": edges, "relation_types": {k: {"ko": v["ko"], "meaning": v["reads"], "symmetric": bool(v.get("symmetric"))} for k, v in RELATIONS.items()}}
    J["profile.json"] = {"published": bool(get("profile")), "profile": next(iter(get("profile").values()), {}), "verified_scope": {"concepts_published": len(concepts), "concepts_assessed": len(mast)}}
    J["competencies.json"] = {"competencies": [{**c, "concept_ids": keep(c["concept_ids"], concepts), "evidence_ids": keep(c["evidence_ids"], evid)} for _, c in sorted(comps.items())]}
    J["projects.json"] = {"projects": [{**p, "concept_ids": keep(p["concept_ids"], concepts), "evidence_ids": keep(p["evidence_ids"], evid)} for _, p in sorted(get("project").items())]}
    J["evidence_index.json"] = {"evidence": [{**e, "concept_ids": keep(e["concept_ids"], concepts)} for _, e in sorted(evid.items(), key=lambda x: (x[1]["occurred_at"], x[0]))]}
    J["open_questions.json"] = {"questions": [{**q, "concept_ids": keep(q["concept_ids"], concepts), "prerequisite_ids": keep(q["prerequisite_ids"], concepts)} for _, q in sorted(get("question").items(), key=lambda x: (str(x[1]["asked_at"]), x[0]))]}
    ev_rows = [{**e, "concept_ids": keep(e["concept_ids"], concepts), "evidence_ids": keep(e["evidence_ids"], evid), "competency_ids": keep(e["competency_ids"], comps), "corrects_event_id": e["corrects_event_id"] if e["corrects_event_id"] in events else None} for e in events.values()]
    ev_rows.sort(key=lambda e: (e["occurred_at"], e["event_id"]))
    as_rows = [{"record": "assessment", **p, "evidence_ids": keep(p["evidence_ids"], evid)} for m in mast.values() for p in m["points"]]
    as_rows += [{"record": "correction", "concept_id": m["concept_id"], **f} for m in mast.values() for f in m["corrections"]]
    as_rows.sort(key=lambda a: (a.get("assessed_at") or a["recorded_at"], a["assessment_id"], a["record"]))
    jsonl = {"learning_events.jsonl": ev_rows, "assessment_history.jsonl": as_rows}

    core = {k: sha(v) for k, v in {**files, **{k: canonical(v) for k, v in J.items()}, **{k: canonical(v) for k, v in jsonl.items()}}.items()}
    rev = "pub-" + sha(core)[:12]
    prev = previous_manifest or {}
    stamp = prev["generated_at"] if prev.get("revision") == rev else (now or now_iso())
    for name, obj in J.items():
        files["public-data/" + name] = dump_json({"schema_version": SCHEMA_VERSION, "data_revision": rev, "generated_at": stamp, "assessment_note": LIMITS, **obj})
    for name, rows in jsonl.items():
        files["public-data/" + name] = "".join(canonical(r) + "\n" for r in rows)
    manifest = {"schema_version": SCHEMA_VERSION, "revision": rev, "generated_at": stamp, "license": LICENSE_NOTE, "limitations": LIMITS,
                "files": [{"path": p, "sha256": sha(t), "bytes": len(t.encode("utf-8")), "media_type": "application/json" if p.endswith(".json") else "application/x-ndjson" if p.endswith(".jsonl") else "text/markdown"} for p, t in sorted(files.items())]}
    files["public-data/data_manifest.json"] = dump_json(manifest)
    return files


def projection(ws: Workspace, state: State | None = None) -> dict[str, str]:
    state = state or State(ws)
    snaps: dict[str, dict] = {}
    for (kind, item), a in approved(state).items():
        snaps.setdefault(kind, {})[item] = a["snapshot"]
    old = repo_path(ws) / "public-data" / "data_manifest.json"
    prev = load_json(old) if old.is_file() else None
    return project(snaps, state.resolve, prev, now_iso(ws.tz))


def leak_check(state: State, files: dict[str, str]) -> list[dict]:
    """승인되지 않은 ID, 비공개 원문, 경로, 금지어가 결과물에 섞였는지 확인한다."""
    ok = approved(state)
    public_ids = {i for _, i in ok}
    private_ids = {i for _, i in item_ids(state)} - public_ids
    private_ids |= {a["assessment_id"] for a in state.assessments if a.get("concept_id") and ("mastery", a["concept_id"]) not in ok and a.get("record") != "status"}
    texts = {}
    shown = _plain([a["snapshot"] for a in ok.values()])
    for eid, e in state.evidence.items():
        if len(e["content"]) >= 15 and e["content"] not in shown:
            texts[e["content"]] = "근거 원문"
    for n in state.notes.values():
        for para in n.section("my_notes").split("\n"):
            if len(para.strip()) >= 15 and para.strip() not in shown:
                texts[para.strip()] = "나의 메모"
    for e in state.events:
        for t in (e["observed_behavior"], e.get("interpretation") or ""):
            if len(t) >= 15 and t not in shown:
                texts[t] = "학습 사건 원문"
    out = []
    root = str(state.reader.ws.root if hasattr(state.reader, "ws") else state.reader.root)
    names = {state.title(c) for k, c in item_ids(state) if k == "concept" and ("concept", c) not in ok and len(state.title(c)) >= 3}
    id_rx = re.compile(r"\b(?:c|e|le|a|r|q|g|k|j|p|s|t|pkg)-[A-Za-z0-9][\w.-]*")
    for path, text in files.items():
        flat = text + ("\n" + json.dumps(text, ensure_ascii=False) if "\\" in text else "")
        for found in set(id_rx.findall(text)) & private_ids:
            out.append({"severity": "block", "rule": "승인되지 않은 ID", "where": path, "line": 0, "excerpt": found})
        for t, why in texts.items():
            if t in flat or json.dumps(t, ensure_ascii=False)[1:-1] in flat:
                out.append({"severity": "block", "rule": f"비공개 {why}", "where": path, "line": 0, "excerpt": t[:4] + "…"})
        if root in flat or root.replace("\\", "\\\\") in flat:
            out.append({"severity": "block", "rule": "비공개 작업공간 경로", "where": path, "line": 0, "excerpt": "…"})
        for nm in names:
            if nm in text:
                out.append({"severity": "warn", "rule": "공개하지 않은 개념 이름이 본문에 나옴", "where": path, "line": 0, "excerpt": nm})
        out += scan_text(text, path, state.config.get("sensitive_terms", []))
    return out


# ---------- 공개 저장소에 반영 ----------
def repo_path(ws: Workspace) -> Path:
    p = Path(ws.config.get("public_repo") or REPO_ROOT).resolve()
    if inside(ws.root, p) and not os.environ.get("EPISTEME_ALLOW_NESTED_TEST"):
        raise EpistemeError("비공개 작업공간이 공개 저장소 안에 있습니다.", "작업공간을 저장소 밖으로 옮기세요.")
    return p


def _existing(repo: Path) -> dict[str, str]:
    out = {}
    for d in OUT_DIRS:
        base = repo / d
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and p.name not in ("README.md", ".gitkeep"):
                    out[p.relative_to(repo).as_posix()] = p.read_text(encoding="utf-8")
    return out


def load_revision(files: dict[str, str]) -> str:
    return json.loads(files["public-data/data_manifest.json"])["revision"]


def plan_publish(ws: Workspace) -> dict:
    state = State(ws)
    vault.guard(state)
    files = projection(ws, state)
    now = _existing(repo_path(ws))
    findings = leak_check(state, files)
    changes = [{"path": p, "change": "added" if p not in now else "modified", "before": now.get(p, ""), "after": t} for p, t in sorted(files.items()) if now.get(p) != t]
    changes += [{"path": p, "change": "deleted", "before": now[p], "after": ""} for p in sorted(set(now) - set(files))]
    return {"changes": changes, "findings": findings, "blocked": any(f["severity"] == "block" for f in findings), "token": sha([load_revision(files), sorted((p, sha(t)) for p, t in now.items())])[:20], "notice": NOTICE, "files": files}


def apply_publish(ws: Workspace, token: str, confirmed: bool) -> dict:
    if not confirmed:
        raise EpistemeError("명시적으로 승인해야 공개 자료를 만듭니다.", NOTICE)
    plan = plan_publish(ws)
    if plan["blocked"]:
        raise EpistemeError("공개할 수 없는 정보가 발견되어 중단했습니다.", "표시된 항목을 고치거나 공개 승인을 취소하세요.", [f for f in plan["findings"] if f["severity"] == "block"])
    if token != plan["token"]:
        raise EpistemeError("확인한 뒤 내용이 바뀌었습니다.", "변경 내용을 다시 확인하세요.")
    repo = repo_path(ws)
    for c in plan["changes"]:
        path = repo / c["path"]
        if c["path"].split("/")[0] not in OUT_DIRS or not inside(path, repo):
            raise EpistemeError("허용되지 않은 공개 경로입니다.")
        if c["change"] == "deleted":
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(c["after"], encoding="utf-8", newline="\n")
            os.replace(tmp, path)
    problems = verify_public(repo)
    if problems:
        raise EpistemeError("공개 자료 검증에 실패했습니다. 커밋하지 마세요.", "python -m episteme validate --public 으로 자세히 볼 수 있습니다.", problems)
    ws.log("publish", f"공개 자료를 갱신했습니다({len(plan['changes'])}개 파일).")
    return {"written": len(plan["changes"]), "changes": [{k: c[k] for k in ("path", "change")} for c in plan["changes"]]}


PUBLIC_SCHEMA = {"profile.json": "profile", "knowledge_index.json": "knowledge_index", "knowledge_graph.json": "knowledge_graph", "competencies.json": "competencies", "projects.json": "projects",
                 "evidence_index.json": "evidence_index", "open_questions.json": "open_questions", "data_manifest.json": "data_manifest", "learning_events.jsonl": "learning_event", "assessment_history.jsonl": "assessment_record"}


def verify_public(repo: Path = REPO_ROOT) -> list[dict]:
    """공개 저장소만으로 하는 검사(CI에서도 실행). 승인 절차를 거치지 않은 수정은 checksum으로 드러난다."""
    out: list[dict] = []
    bad = lambda where, rule, extra="": out.append({"severity": "block", "rule": rule, "where": where, "line": 0, "excerpt": extra})
    files = _existing(repo)
    mpath = "public-data/data_manifest.json"
    if mpath not in files:
        return [{"severity": "block", "rule": "data_manifest.json 없음", "where": mpath, "line": 0, "excerpt": ""}]
    try:
        listed = {f["path"]: f["sha256"] for f in json.loads(files[mpath])["files"]}
    except (json.JSONDecodeError, KeyError, TypeError):
        return [{"severity": "block", "rule": "data_manifest.json을 읽을 수 없음", "where": mpath, "line": 0, "excerpt": ""}]
    for p, t in files.items():
        if p != mpath and listed.get(p) != sha(t):
            bad(p, "승인 절차를 거치지 않은 변경" if p in listed else "승인 목록에 없는 파일")
        out += [f for f in scan_text(t, p) if f["severity"] == "block"]
    for p in set(listed) - set(files):
        bad(p, "승인 목록에 있지만 없는 파일")
    parsed = {}
    for name, schema in PUBLIC_SCHEMA.items():
        rel = "public-data/" + name
        if rel not in files:
            bad(rel, "필수 공개 데이터 없음")
            continue
        v = jsonschema.Draft202012Validator(load_json(REPO_ROOT / "schemas" / "public" / f"{schema}.schema.json"))
        try:
            rows = [json.loads(l) for l in files[rel].splitlines() if l] if name.endswith("l") else [json.loads(files[rel])]
        except json.JSONDecodeError as e:
            bad(rel, "JSON 형식 오류", str(e)[:80])
            continue
        parsed[name] = rows
        for i, r in enumerate(rows):
            for e in v.iter_errors(r):
                bad(f"{rel}#{i}", "스키마 불일치", (".".join(map(str, e.absolute_path)) + ": " + e.message)[:160])
    if len(parsed) == len(PUBLIC_SCHEMA):
        g = parsed["knowledge_graph.json"][0]
        nodes, ev = {n["id"] for n in g["nodes"]}, {e["evidence_id"] for e in parsed["evidence_index.json"][0]["evidence"]}
        for e in g["edges"]:
            if e["source_id"] not in nodes or e["target_id"] not in nodes:
                bad("public-data/knowledge_graph.json", "없는 개념을 가리키는 관계", e["edge_id"])
        for name in ("learning_events.jsonl", "assessment_history.jsonl"):
            for r in parsed[name]:
                for c in r.get("concept_ids") or [r.get("concept_id")]:
                    if c and c not in nodes:
                        bad("public-data/" + name, "없는 개념 참조", c)
                for i in r.get("evidence_ids") or []:
                    if i not in ev:
                        bad("public-data/" + name, "공개되지 않은 근거 참조", i)
        slugs = {n["slug"] for n in g["nodes"]}
        have = {Path(p).stem for p in files if p.startswith("public-content/concepts/")}
        if slugs != have:
            bad("public-content/concepts", "그래프와 개념 파일 목록이 다름", ", ".join(sorted(slugs ^ have))[:120])
    return out


# ---------- Git (항상 공개 폴더만) ----------
def git(repo: Path, *args, timeout=60) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C.UTF-8"}
    try:
        return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except FileNotFoundError:
        raise EpistemeError("Git이 설치되어 있지 않습니다.", "https://git-scm.com 에서 Git을 설치하세요.") from None
    except subprocess.TimeoutExpired:
        raise EpistemeError("Git 응답이 없습니다.", "네트워크와 GitHub 로그인 상태를 확인하세요. 로그인 창이 필요하면 터미널에서 git push를 한 번 실행하세요.") from None


def git_status(ws: Workspace) -> dict:
    repo = repo_path(ws)
    if git(repo, "rev-parse", "--is-inside-work-tree").returncode:
        return {"is_repo": False}
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    remote = git(repo, "remote", "get-url", "origin")
    remote_url = re.sub(r"//[^@/]+@", "//", remote.stdout.strip()) if not remote.returncode else None
    changed = [l[3:] for l in git(repo, "status", "--porcelain", "-uall", "--", *OUT_DIRS).stdout.splitlines()]
    ahead = git(repo, "log", "--oneline", f"origin/{branch}..HEAD")
    return {"is_repo": True, "branch": branch, "remote": remote_url, "changed": changed, "unpushed": ahead.stdout.splitlines() if not ahead.returncode else None}


def git_commit(ws: Workspace, message: str, confirmed: bool) -> dict:
    if not confirmed:
        raise EpistemeError("커밋을 승인해야 합니다.")
    repo = repo_path(ws)
    problems = verify_public(repo)
    if problems:
        raise EpistemeError("공개 자료 검증에 실패해 커밋하지 않았습니다.", "", problems)
    git(repo, "add", "-A", "--", *OUT_DIRS)
    names = git(repo, "diff", "--cached", "--name-only", "--", *OUT_DIRS).stdout.split("\n")
    if not any(names):
        return {"committed": False, "message": "바뀐 공개 자료가 없습니다."}
    r = git(repo, "commit", "-m", (message or "공개 자료 갱신")[:200], "--", *OUT_DIRS)
    if r.returncode:
        raise EpistemeError("커밋하지 못했습니다.", (r.stderr or r.stdout).strip()[-400:])
    done = [x for x in git(repo, "show", "--name-only", "--format=", "HEAD").stdout.splitlines() if x]
    if any(x.split("/")[0] not in OUT_DIRS for x in done):
        raise EpistemeError("예상하지 못한 파일이 커밋에 들어갔습니다. push하지 마세요.", ", ".join(done[:10]))
    return {"committed": True, "files": done}


def git_push(ws: Workspace, confirmed: bool) -> dict:
    if not confirmed:
        raise EpistemeError("인터넷에 공개하는 단계입니다. 명시적으로 승인해야 합니다.", NOTICE)
    repo = repo_path(ws)
    problems = verify_public(repo)
    if problems:
        raise EpistemeError("공개 자료 검증에 실패해 올리지 않았습니다.", "", problems)
    st = git_status(ws)
    if not st.get("remote"):
        raise EpistemeError("연결된 GitHub 저장소가 없습니다.", "docs/08_GITHUB_PAGES_DEPLOY.md를 따라 연결하세요.")
    r = git(repo, "push", "origin", f"HEAD:{st['branch']}", timeout=180)
    if r.returncode:
        raise EpistemeError("GitHub에 올리지 못했습니다.", (r.stderr or r.stdout).strip()[-400:])
    ws.log("push", f"{st['branch']} 브랜치를 올렸습니다.")
    return {"pushed": True, "branch": st["branch"], "remote": st["remote"]}
