"""작업공간 전체를 읽어 하나의 상태로 만든다. 모든 화면과 산출물은 여기서 파생된다."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from . import ledger, mastery
from .notes import Note, NoteError, links
from .util import REPO_ROOT, load_json, norm, parse_time, sha

KNOWLEDGE = "vault/01_KNOWLEDGE"
GROWTH = "vault/06_GROWTH_CHRONICLE"
NOTES_STATE = ".episteme/notes_state.json"
RELATIONS = load_json(REPO_ROOT / "schemas" / "relations.json")["relations"]
DOMAINS = load_json(REPO_ROOT / "schemas" / "domains.json")["domains"]
EVENT_TYPES = {
    "question": "질문", "gap_discovered": "지식 공백 발견", "explanation_received": "설명을 받음", "independent_explanation": "스스로 설명",
    "misconception_detected": "오개념 발견", "misconception_corrected": "오개념 교정", "conceptual_connection": "개념 연결", "breakthrough": "깨달음",
    "application": "적용", "transfer": "전이", "review": "복습", "forgetting_observed": "망각 관찰", "reassessment": "재평가",
    "project_milestone": "프로젝트 진척", "user_correction": "사용자 정정", "assessment_superseded": "평가 정정",
}


def domain_name(key: str) -> str:
    return DOMAINS.get(key, {}).get("ko", key or "기타")


def fold(rows: list[dict], key: str) -> dict[str, dict]:
    """같은 ID의 여러 revision 중 마지막 것"""
    out: dict[str, dict] = {}
    for r in rows:
        out[r[key]] = {**r, "first_recorded_at": out.get(r[key], r).get("first_recorded_at", r.get("recorded_at"))}
    return out


class State:
    def __init__(self, reader):
        self.reader, self.tz, self.config = reader, reader.tz, reader.config
        self.notes: dict[str, Note] = {}
        self.growth: dict[str, Note] = {}
        self.unidentified: list[Note] = []
        self.problems: list[dict] = []
        for rel in reader.list(KNOWLEDGE, ".md"):
            self._load(rel, self.notes, "concept")
        for rel in reader.list(GROWTH, ".md"):
            self._load(rel, self.growth, "growth")
        L = lambda n: ledger.load(reader, n)
        self.events = L("learning_events")
        self.evidence = {e["evidence_id"]: e for e in L("evidence")}
        self.assessments = L("assessments")
        self.edge_log = L("edges")
        self.edges = {k: v for k, v in fold(self.edge_log, "edge_id").items() if v.get("status", "active") == "active"}
        self.questions = fold(L("questions"), "question_id")
        self.review_tasks = fold(L("review_tasks"), "review_task_id")
        self.profile_log = L("profile")
        self.competencies = fold(L("competencies"), "competency_id")
        self.projects = fold(L("projects"), "project_id")
        self.sources = fold(L("sources"), "source_id")
        self.packages = L("packages")
        self.approvals = L("approvals")
        self.notes_state = json.loads(reader.read_text(NOTES_STATE) or '{"concepts": {}, "growth": {}}')
        self.rubric = mastery.rubric(self.config.get("active_rubric", "v1"))
        self._names = None
        self._cache: dict = {}
        self._ev_by, self._as_by, self._ed_by = {}, {}, {}
        for e in self.events:
            for c in e.get("concept_ids", []):
                self._ev_by.setdefault(c, []).append(e)
        for a in self.assessments:
            if a.get("concept_id"):
                self._as_by.setdefault(a["concept_id"], []).append(a)
        by_id = {a["assessment_id"]: a["concept_id"] for a in self.assessments if a.get("record") != "status"}
        for a in self.assessments:
            if a.get("record") == "status" and a["target_id"] in by_id and not a.get("concept_id"):
                self._as_by.setdefault(by_id[a["target_id"]], []).append(a)
        for e in self.edges.values():
            self._ed_by.setdefault(e["source_id"], []).append(e)
            self._ed_by.setdefault(e["target_id"], []).append(e)

    def _load(self, rel, into, kind):
        try:
            note = Note.parse(rel, self.reader.read_text(rel) or "")
        except NoteError as e:
            self.problems.append({"kind": "broken_note", "file": rel, "line": e.line, "message": e.message, "hint": e.hint})
            return
        nid = note.meta.get("id")
        if not nid:
            if kind == "concept":
                self.unidentified.append(note)
            return
        nid = str(nid)
        if nid in into:
            self.problems.append({"kind": "duplicate_id", "file": rel, "line": 2, "message": f"{rel}: 같은 ID({nid})를 가진 노트가 이미 있습니다: {into[nid].rel}",
                                  "hint": "복사한 노트라면 속성에서 id 줄을 지우세요. 다음 반영 때 새 ID가 부여됩니다."})
            return
        into[nid] = note

    # ---- 이름 찾기 ----
    def names(self) -> dict[str, str]:
        if self._names is None:
            self._names = {}
            for pick in (lambda n: [n.rel.rsplit("/", 1)[-1][:-3], n.meta.get("title"), n.meta.get("slug")],
                         lambda n: [n.meta.get("title_en"), *(n.meta.get("aliases") or [])]):
                for cid, n in self.notes.items():
                    for name in pick(n):
                        if name and norm(name):
                            self._names.setdefault(norm(name), cid)
        return self._names

    def resolve(self, name) -> str | None:
        if name in self.notes:
            return name
        return self.names().get(norm(name))

    def title(self, cid: str) -> str:
        n = self.notes.get(cid)
        return str(n.meta.get("title") or cid) if n else cid

    def stem(self, cid: str) -> str:
        return self.notes[cid].rel.rsplit("/", 1)[-1][:-3]

    def wikilink(self, cid: str) -> str:
        stem, title = self.stem(cid), self.title(cid)
        return f"[[{stem}]]" if stem == title else f"[[{stem}|{title}]]"

    # ---- 관계 ----
    def edges_of(self, cid: str) -> list[dict]:
        return sorted(self._ed_by.get(cid, []), key=lambda e: (e["relation_type"], e["edge_id"]))

    def prerequisites(self, cid: str) -> list[str]:
        return [e["source_id"] for e in self.edges_of(cid) if e["relation_type"] == "prerequisite_of" and e["target_id"] == cid and e["source_id"] in self.notes]

    def dependents(self, cid: str) -> list[str]:
        return [e["target_id"] for e in self.edges_of(cid) if e["relation_type"] == "prerequisite_of" and e["source_id"] == cid and e["target_id"] in self.notes]

    def parents(self, cid: str) -> list[str]:
        rows = [e for e in self.edges_of(cid) if RELATIONS.get(e["relation_type"], {}).get("hierarchy") and e["source_id"] == cid and e["target_id"] in self.notes]
        return [e["target_id"] for e in sorted(rows, key=lambda e: (e["created_at"], e["edge_id"]))]

    def depths(self) -> dict[str, int]:
        """선수 지식 깊이. 순환이 있어도 멈추지 않는다."""
        out: dict[str, int] = {}

        def visit(c, seen):
            if c in out:
                return out[c]
            if c in seen:
                return 0
            out_c = max((visit(p, seen | {c}) + 1 for p in self.prerequisites(c)), default=0)
            out[c] = out_c
            return out_c

        for c in sorted(self.notes):
            visit(c, frozenset())
        return out

    # ---- 평가 ----
    def events_of(self, cid):
        return self._ev_by.get(cid, [])

    def assessments_of(self, cid):
        return self._as_by.get(cid, [])

    def summary(self, cid: str, as_of=None, known_at=None, now: datetime | None = None, rubric=None) -> dict:
        key = (cid, str(as_of), str(known_at), str(now), (rubric or self.rubric)["version"])
        if key not in self._cache:
            ev = self.evidence if known_at is None else {k: v for k, v in self.evidence.items() if parse_time(v["recorded_at"]) <= known_at}
            events = self.events_of(cid) if known_at is None else [e for e in self.events_of(cid) if parse_time(e["recorded_at"]) <= known_at]
            self._cache[key] = mastery.summarize(self.assessments_of(cid), ev, events, rubric or self.rubric, as_of, known_at, now)
        return self._cache[key]

    def review_needed(self, cid: str, now: datetime | None = None) -> bool:
        s = self.summary(cid)
        return bool(s["review_due"]) and parse_time(s["review_due"]) <= (now or datetime.now(timezone.utc))

    # ---- 프로필 ----
    def profile(self) -> dict:
        out: dict = {}
        for r in self.profile_log:
            f, v = r["field"], r["value"]
            if r["op"] == "set":
                out[f] = {"value": v, "basis": r.get("basis"), "at": r["recorded_at"]}
            else:
                items = out.setdefault(f, [])
                if not isinstance(items, list):
                    items = out[f] = []
                items[:] = [i for i in items if norm(i["value"]) != norm(v)]
                if r["op"] == "add":
                    items.append({"value": v, "basis": r.get("basis"), "at": r["recorded_at"], "patch_id": r.get("patch_id")})
        return {k: v for k, v in out.items() if v}

    # ---- 버전 ----
    def concept_fingerprint(self, cid: str) -> str:
        n = self.notes[cid]
        last = [a["assessment_id"] if a.get("record") != "status" else a["target_id"] + a["action"] for a in self.assessments_of(cid)]
        return sha([{k: n.meta.get(k) for k in ("title", "title_en", "aliases", "domain", "description")}, n.sections(), last])[:16]

    def revision(self) -> str:
        """지식 상태 전체를 대표하는 짧은 해시. context와 package의 base_revision으로 쓴다."""
        parts = {c: self.concept_fingerprint(c) for c in sorted(self.notes)}
        for name in ("learning_events", "evidence", "assessments", "edges", "questions", "profile", "competencies", "projects"):
            parts["_" + name] = sha(self.reader.read_text(ledger.NAMES[name]) or "")[:16]
        return "rev-" + sha(parts)[:12]

    def broken_links(self) -> list[dict]:
        stems = {rel.rsplit("/", 1)[-1].rsplit(".", 1)[0].casefold() for rel in self.reader.list("vault")}
        out = []
        for cid, n in self.notes.items():
            for target, _ in links(n.body):
                if target.rsplit("/", 1)[-1].casefold() not in stems and not self.resolve(target):
                    out.append({"concept_id": cid, "file": n.rel, "target": target})
        return out

    def prerequisite_cycles(self, extra=()) -> list[list[str]]:
        graph: dict[str, set] = {}
        for e in [*self.edges.values(), *extra]:
            if e["relation_type"] == "prerequisite_of":
                graph.setdefault(e["source_id"], set()).add(e["target_id"])
        return cycles(graph)


def cycles(graph: dict[str, set]) -> list[list[str]]:
    """강하게 연결된 묶음 중 크기 2 이상(또는 자기 자신을 가리키는 것)"""
    index, low, stack, on, out = {}, {}, [], set(), []
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, iter(sorted(graph.get(root, ()))))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on.add(root)
        while work:
            v, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = len(index)
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(sorted(graph.get(w, ())))))
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    comp = []
                    while True:
                        w = stack.pop()
                        on.discard(w)
                        comp.append(w)
                        if w == v:
                            break
                    if len(comp) > 1 or v in graph.get(v, ()):
                        out.append(sorted(comp))
    return out
