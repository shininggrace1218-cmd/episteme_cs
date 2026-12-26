"""Learning Update Package: 읽기 → 검증 → 기존 지식과 대조 → 미리보기 → 한 번에 반영."""
from __future__ import annotations

import difflib
import json
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jsonschema

from . import backup, ledger, mastery, vault
from .notes import HEADING, Note
from .state import DOMAINS, EVENT_TYPES, GROWTH, RELATIONS, State, domain_name
from .util import REPO_ROOT, EpistemeError, day, dump_json, filename, load_json, make_id, norm, now_iso, parse_time, sha
from .workspace import Workspace

MAX_BYTES = 5_000_000
GROWTH_KIND = {"observation": "3인칭 관찰", "essay": "1인칭 에세이", "report_monthly": "월간 보고서", "report_quarterly": "분기 보고서", "report_annual": "연간 보고서"}


class Invalid(Exception):
    def __init__(self, errors, package=None):
        super().__init__("invalid package")
        self.errors, self.package = errors, package


@lru_cache
def _validator():
    schema = load_json(REPO_ROOT / "schemas" / "learning-update-package.schema.json")
    return jsonschema.Draft202012Validator(schema)


# ---------- 읽기와 형식 검사 ----------
def extract_json(raw: str):
    """파일 내용이나 채팅에서 복사한 글에서 JSON 객체 하나를 꺼낸다."""
    if len(raw.encode("utf-8", "replace")) > MAX_BYTES:
        raise Invalid([err("", "파일이 너무 큽니다(5MB 초과).")])
    text = raw.lstrip("\ufeff").strip()
    fences = re.findall(r"```(?:json)?[ \t]*\n(.*?)```", text, re.S)
    if not text.startswith("{") and fences:
        text = max(fences, key=len).strip()
    start = text.find("{")
    if start < 0:
        raise Invalid([err("", "JSON을 찾지 못했습니다. 중괄호 { 로 시작하는 내용 전체를 붙여넣으세요.")])

    def no_dup(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise Invalid([err(k, "같은 이름의 필드가 두 번 나옵니다.")])
            d[k] = v
        return d

    try:
        obj, _ = json.JSONDecoder(object_pairs_hook=no_dup, parse_constant=lambda c: (_ for _ in ()).throw(Invalid([err("", f"숫자로 쓸 수 없는 값입니다: {c}")]))).raw_decode(text[start:])
    except json.JSONDecodeError as e:
        near = text[start:][max(0, e.pos - 40):e.pos + 20].replace("\n", " ")
        raise Invalid([err("", f"JSON 형식 오류({e.lineno}번째 줄, {e.colno}번째 글자 근처: …{near}…). 답변이 중간에 잘렸을 수 있습니다.")]) from None
    except RecursionError:
        raise Invalid([err("", "구조가 너무 깊습니다.")]) from None
    if not isinstance(obj, dict):
        raise Invalid([err("", "최상위는 객체여야 합니다.")])
    return obj


def err(path, message):
    return {"path": path, "message": message}


def _korean(e) -> str:
    v = e.validator
    if v == "required":
        return f"필수 필드가 없습니다: {re.findall(chr(39) + '(.+?)' + chr(39), e.message)[0]}"
    if v == "enum":
        return f"허용되지 않는 값 {e.instance!r}. 가능한 값: {', '.join(str(x) for x in e.validator_value)}"
    if v == "type":
        return f"값의 종류가 다릅니다(필요: {e.validator_value})."
    if v in ("minimum", "maximum"):
        return f"범위를 벗어났습니다: {e.instance}"
    if v == "pattern":
        return f"형식이 다릅니다: {e.instance!r}"
    if v in ("maxLength", "maxItems"):
        return f"너무 깁니다(최대 {e.validator_value})."
    if v == "anyOf" and e.context:
        deepest = max(e.context, key=lambda c: len(c.absolute_path))
        return _korean(deepest)
    return e.message[:200]


def check_schema(pkg: dict) -> tuple[list, list]:
    errors, warnings = [], []
    for e in _validator().iter_errors(pkg):
        leafs = [c for c in e.context if c.validator != "type"] if e.validator == "anyOf" else [e]
        extra = [c for c in leafs if c.validator == "additionalProperties"]
        path = ".".join(str(p) for p in e.absolute_path)
        if extra and len(extra) == len(leafs):
            warnings.append(err(path, "알 수 없는 필드는 무시했습니다: " + ", ".join(re.findall(r"'([^']+)'", extra[0].message.split("(")[-1]))))
        else:
            errors.append(err(path, _korean(e)))
    return errors, warnings


def repair_prompt(errors) -> str:
    rows = "\n".join(f"- {e['path'] or '(전체)'}: {e['message']}" for e in errors[:30])
    return ("방금 만든 EPISTEME Learning Update Package가 검증을 통과하지 못했습니다. 아래 문제만 고쳐서 JSON 전체를 하나의 코드 블록으로 다시 출력해 주세요. "
            "근거가 없는 점수나 ID는 새로 지어내지 말고 null로 두거나 그 항목을 빼 주세요. package_id는 그대로 유지하세요.\n\n" + rows)


# ---------- 계획 ----------
class Plan:
    def __init__(self):
        self.errors, self.warnings, self.decisions, self.changes, self.ops = [], [], [], [], []
        self.ledger: dict[str, list] = {}
        self.package: dict = {}
        self.sha = ""
        self.status = "ready"
        self.token = ""

    def public(self) -> dict:
        return {"status": self.status, "package_id": self.package.get("package_id"), "token": self.token, "errors": self.errors, "warnings": self.warnings,
                "decisions": self.decisions, "changes": self.changes, "repair_prompt": repair_prompt(self.errors) if self.errors else None,
                "uncertainties": self.package.get("uncertainties") or [] if isinstance(self.package, dict) else []}


def content_sha(pkg: dict) -> str:
    return sha({k: v for k, v in pkg.items() if k not in ("package_id", "created_at")})


def build_plan(state: State, raw: str, choices: dict | None = None, exclude=()) -> Plan:
    plan = Plan()
    choices, exclude = choices or {}, set(exclude or ())
    try:
        pkg = extract_json(raw)
        plan.package = pkg
        plan.errors, plan.warnings = check_schema(pkg)
        if plan.errors:
            raise Invalid(plan.errors, pkg)
        plan.sha = content_sha(pkg)
        for p in state.packages:
            if p["status"] != "applied":
                continue
            if p["sha"] == plan.sha:
                plan.status = "duplicate"
                plan.warnings.append(err("", f"이미 반영한 패키지입니다({day(p['recorded_at'])}, {p['package_id']}). 다시 반영하지 않습니다."))
                return plan
            if p["package_id"] == pkg["package_id"]:
                raise Invalid([err("package_id", "같은 package_id로 다른 내용이 이미 반영되었습니다. 추가 내용이라면 새 package_id로 다시 만들어 달라고 하세요.")], pkg)
        _Builder(state, plan, choices, exclude).run()
        if plan.errors:
            raise Invalid(plan.errors, pkg)
    except Invalid as e:
        plan.errors, plan.status = e.errors, "invalid"
    plan.token = sha([state.revision(), plan.sha])[:20]
    return plan


class _Builder:
    def __init__(self, state, plan, choices, exclude):
        self.s, self.p, self.choices, self.exclude = state, plan, choices, exclude
        self.pkg, self.pid = plan.package, plan.package["package_id"]
        self.at = now_iso(state.tz)
        self.cids: dict[str, str] = {}
        self.new: dict[str, dict] = {}
        self.new_names: dict[str, str] = {}
        self.eids: dict[str, str] = {}
        self.evidence = dict(state.evidence)
        self.comp: dict[str, str] = {}
        self.base = json.loads(state.reader.read_text(f".episteme/revisions/{self.pkg.get('base_revision')}.json") or "null") if re.fullmatch(r"rev-[0-9a-f]{12}", self.pkg.get("base_revision") or "") else None

    # 도우미
    def rows(self, key):
        return self.pkg.get(key) or []

    def error(self, path, msg):
        self.p.errors.append(err(path, msg))

    def warn(self, path, msg):
        self.p.warnings.append(err(path, msg))

    def add(self, name, rec, **change):
        self.p.ledger.setdefault(name, []).append({**rec, "package_id": self.pid})
        if change:
            self.p.changes.append(change)

    def decide(self, did, question, options, default, **extra):
        value = self.choices.get(did, default)
        if value not in [o["value"] for o in options]:
            value = default
        self.p.decisions.append({"id": did, "question": question, "options": options, "default": default, "value": value, **extra})
        return value

    def cid(self, ref, path):
        got = self.cids.get(ref) or self.s.resolve(ref) or self.new_names.get(norm(ref))
        if not got:
            self.error(path, f"개념 '{ref}'을(를) 찾을 수 없습니다. concepts에 추가하거나 컨텍스트에 있는 ID를 쓰세요.")
        return got

    def cid_list(self, refs, path):
        return list(dict.fromkeys(x for i, r in enumerate(refs or []) if (x := self.cid(r, f"{path}.{i}"))))

    def eid_list(self, refs, path):
        out = []
        for i, r in enumerate(refs or []):
            e = self.eids.get(r) or (r if r in self.evidence else None)
            if e:
                out.append(e)
            else:
                self.error(f"{path}.{i}", f"근거 '{r}'을(를) 찾을 수 없습니다. evidence에 추가하거나 참조를 빼세요.")
        return list(dict.fromkeys(out))

    def time(self, value, path):
        try:
            text = str(value).replace(" ", "T")
            t = parse_time(text)
            if t > datetime.now(timezone.utc) + timedelta(days=1):
                self.error(path, f"미래 날짜입니다: {value}")
            if len(text) > 10 and not re.search(r"(Z|[+-]\d{2}:?\d{2})$", text):  # 시간대가 없으면 작업공간 시간대로 본다
                from zoneinfo import ZoneInfo
                text = datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(self.s.tz)).isoformat()
            return text
        except ValueError:
            self.error(path, f"없는 날짜입니다: {value}")
            return self.at

    def run(self):
        self.revision_check()
        self.concepts()
        self.collect_evidence()
        self.edges()
        self.competencies_ids()
        self.events()
        self.assessments()
        self.rest()
        for u in self.rows("uncertainties"):
            self.warn("uncertainties", f"AI가 남긴 불확실성: {u}")

    def revision_check(self):
        base = self.pkg.get("base_revision")
        if not base or base == "unknown":
            self.warn("base_revision", "어떤 시점의 컨텍스트를 보고 만들었는지 알 수 없습니다. 기존 내용과의 차이를 직접 확인하세요.")
        elif self.base is None:
            self.warn("base_revision", f"이 작업공간에서 만든 적 없는 기준 버전입니다({base}).")

    def concepts(self):
        for i, c in enumerate(self.rows("concepts")):
            path = f"concepts.{i}"
            ref = c["ref"]
            if ref in self.cids:
                self.error(path, f"별칭 '{ref}'이(가) 두 번 쓰였습니다.")
                continue
            cid = None
            if c.get("concept_id"):
                cid = c["concept_id"] if c["concept_id"] in self.s.notes else None
                if not cid:
                    self.warn(path, f"concept_id '{c['concept_id']}'은(는) 존재하지 않아 이름으로 찾습니다.")
            exact = cid or self.s.resolve(c["title"]) or (self.s.resolve(c["title_en"]) if c.get("title_en") else None)
            if not exact:
                exact = self.new_names.get(norm(c["title"]))
            if not exact:
                near = self.similar(c)
                if near:
                    pick = self.decide(f"merge:{ref}", f"새 개념 '{c['title']}'이(가) 기존 '{self.s.title(near)}'과(와) 비슷합니다.",
                                       [{"value": "new", "label": "새 개념으로 추가"}, {"value": near, "label": f"'{self.s.title(near)}'에 합치기"}], "new")
                    exact = near if pick == near else None
            if exact:
                self.cids[ref] = exact
                if exact in self.new:
                    for k, v in (c.get("sections") or {}).items():
                        self.new[exact]["sections"].setdefault(k, v or "")
                else:
                    self.update_concept(exact, c, path)
                continue
            slug = self.fresh_slug(c)
            cid = "c-" + slug
            domain = c.get("domain") or "general"
            if domain not in DOMAINS:
                self.warn(path, f"분야 '{domain}'은(는) 목록에 없어 '기타'로 넣습니다.")
                domain = "general"
            self.cids[ref] = cid
            aliases = self.safe_aliases(c, path)
            self.new[cid] = {"id": cid, "slug": slug, "title": c["title"].strip(), "title_en": (c.get("title_en") or "").strip(), "aliases": aliases, "domain": domain,
                             "tags": [t for t in c.get("tags") or [] if not t.startswith(("state/", "review/"))], "description": c.get("description") or "", "sections": {k: v or "" for k, v in (c.get("sections") or {}).items()}}
            for name in (c["title"], c.get("title_en"), *aliases):
                if name:
                    self.new_names.setdefault(norm(name), cid)
            self.p.ops.append(("concept_new", self.new[cid]))
            self.p.changes.append({"key": f"concept:{cid}", "kind": "concept_new", "concept_id": cid, "title": c["title"], "summary": f"새 개념: {c['title']} ({domain_name(domain)})",
                                   "sections": [{"key": k, "label": HEADING[k], "before": "", "after": v} for k, v in self.new[cid]["sections"].items() if v]})

    def similar(self, c):
        best, score = None, 0.0
        mine = [norm(x) for x in (c["title"], c.get("title_en")) if x and len(norm(x)) >= 3]
        for cid, n in self.s.notes.items():
            for other in (n.meta.get("title"), n.meta.get("title_en")):
                o = norm(other)
                if len(o) < 3:
                    continue
                for m in mine:
                    r = difflib.SequenceMatcher(None, m, o).ratio()
                    if r > score:
                        best, score = cid, r
        return best if score >= 0.8 else None

    def fresh_slug(self, c):
        base = vault.new_slug(self.s, c.get("title_en") or "", c["title"])
        slug, i = base, 2
        while "c-" + slug in self.new:
            slug, i = f"{base}-{i}", i + 1
        return slug

    def safe_aliases(self, c, path, own=None):
        out = []
        for a in c.get("aliases") or []:
            hit = self.s.resolve(a) or self.new_names.get(norm(a))
            if hit and hit != own:
                self.warn(path, f"별칭 '{a}'은(는) 이미 다른 개념을 가리켜 넣지 않았습니다.")
            elif a.strip() and norm(a) != norm(c["title"]):
                out.append(a.strip())
        return out

    def update_concept(self, cid, c, path):
        s, note, sections = self.s, self.s.notes[cid], []
        base = ((self.base or {}).get("concepts") or {}).get(cid)
        for key, text in (c.get("sections") or {}).items():
            text, now = (text or "").strip(), note.section(key)
            if not text or text == now or f"section:{cid}:{key}" in self.exclude:
                continue
            owned = vault.user_owned(s, cid, key)
            stale = bool(base and now and base["sections"].get(key, "") != sha(now)[:16])
            action = "ai"
            if owned or stale:
                why = "직접 고친 내용이 있습니다" if owned else "이 패키지를 만든 뒤에 내용이 바뀌었습니다"
                action = self.decide(f"section:{cid}:{key}", f"'{s.title(cid)}'의 '{HEADING[key]}': {why}.",
                                     [{"value": "keep", "label": "지금 내용 유지"}, {"value": "ai", "label": "AI 제안으로 교체"}, {"value": "append", "label": "지금 내용 뒤에 덧붙이기"}], "keep",
                                     before=now, after=text, reason="user_edit" if owned else "stale")
            final = {"keep": now, "ai": text, "append": f"{now}\n\n{text}"}[action]
            sections.append({"key": key, "label": HEADING[key], "before": now, "after": final, "action": action, "item": f"section:{cid}:{key}"})
            if action != "keep":
                self.p.ops.append(("section", {"cid": cid, "key": key, "text": final, "owned": action == "append" and owned}))
        meta = {}
        if c.get("title_en") and not note.meta.get("title_en"):
            meta["title_en"] = c["title_en"].strip()
        if c.get("description") and not note.meta.get("description"):
            meta["description"] = c["description"]
        have = {norm(a) for a in note.meta.get("aliases") or []}
        extra = [a for a in self.safe_aliases(c, path, cid) if norm(a) not in have]
        if norm(c["title"]) not in have | {norm(note.meta.get("title")), norm(note.meta.get("title_en"))}:
            extra.append(c["title"])
        if extra:
            meta["aliases"] = [*(note.meta.get("aliases") or []), *extra]
        if meta:
            self.p.ops.append(("meta", {"cid": cid, "meta": meta}))
        if sections or meta:
            self.p.changes.append({"key": f"concept:{cid}", "kind": "concept_update", "concept_id": cid, "title": s.title(cid), "summary": f"개념 보완: {s.title(cid)}", "sections": sections, "meta": meta})

    def collect_evidence(self):
        seen = {self.ev_print(e): k for k, e in self.s.evidence.items()}
        for i, e in enumerate(self.rows("evidence")):
            path = f"evidence.{i}"
            if e["ref"] in self.eids:
                self.error(path, f"근거 별칭 '{e['ref']}'이(가) 두 번 쓰였습니다.")
                continue
            at = self.time(e["occurred_at"], path + ".occurred_at")
            rec = {"evidence_id": make_id("e", self.pid, e["ref"]), "kind": e["kind"], "demonstrates": e.get("demonstrates") or [], "polarity": e.get("polarity") or "positive", "occurred_at": at,
                   "content": e["content"], "content_type": e.get("content_type") or "summary", "ai_assistance": e["ai_assistance"], "concept_ids": self.cid_list(e.get("concept_refs"), path + ".concept_refs"),
                   "source_ref": e.get("source_ref"), "verification_status": e.get("verification_status") or "unverified", "public_summary": e.get("public_summary"), "visibility": "private",
                   "provenance": {"origin": "package", "session": self.session()}}
            if e["kind"] == "external_certification" and rec["verification_status"] == "external_verified" and not e.get("source_ref"):
                self.error(path, "외부 인증 근거에는 확인할 수 있는 source_ref가 필요합니다.")
            key = self.ev_print(rec)
            if key in seen:
                self.eids[e["ref"]] = seen[key]
                self.warn(path, "이미 기록된 근거라 기존 기록에 연결했습니다.")
                continue
            seen[key] = self.eids[e["ref"]] = rec["evidence_id"]
            self.evidence[rec["evidence_id"]] = rec
            self.add("evidence", rec, key=rec["evidence_id"], kind="evidence", summary=f"근거: {e['content'][:120]}", detail={"kind": e["kind"], "ai_assistance": e["ai_assistance"], "polarity": rec["polarity"], "at": day(at)})

    @staticmethod
    def ev_print(e):
        return sha([day(e["occurred_at"]), e["kind"], norm(e["content"])])

    def session(self):
        ss = self.pkg.get("source_session") or {}
        return {"platform": ss.get("platform"), "title": ss.get("title"), "ref": ss.get("ref"), "model": ss.get("model") or "unknown"}

    def edges(self):
        added = []
        for i, e in enumerate(self.rows("edges")):
            path = f"edges.{i}"
            a, b = self.cid(e["source"], path + ".source"), self.cid(e["target"], path + ".target")
            ids = self.eid_list(e.get("evidence_refs"), path + ".evidence_refs")
            if not a or not b:
                continue
            if a == b:
                self.error(path, "자기 자신과의 관계는 만들 수 없습니다.")
                continue
            rec = vault.edge_record(a, b, e["relation_type"], e.get("rationale") or "", ids, e.get("confidence"), self.at, {"origin": "package", "session": self.session()})
            if rec["edge_id"] in self.s.edges or any(x["edge_id"] == rec["edge_id"] for x in added):
                continue
            old = [x for x in self.s.edge_log if x["edge_id"] == rec["edge_id"]]
            if old:
                rec["revision"] = old[-1].get("revision", 1) + 1
                if old[-1].get("provenance", {}).get("origin") == "user_edit":
                    pick = self.decide(f"edge:{rec['edge_id']}", f"직접 해제했던 관계를 AI가 다시 제안했습니다: {self.name(a)} → {self.name(b)}", [{"value": "skip", "label": "넣지 않음"}, {"value": "add", "label": "다시 추가"}], "skip")
                    if pick == "skip":
                        continue
            added.append(rec)
            self.add("edges", rec, key=rec["edge_id"], kind="edge", summary=f"{self.name(a)} → {RELATIONS[rec['relation_type']]['ko']} → {self.name(b)}", detail={"rationale": rec["rationale"]})
        before = {tuple(c) for c in self.s.prerequisite_cycles()}
        for cyc in self.s.prerequisite_cycles(added):
            if tuple(cyc) not in before:
                self.warn("edges", "선수 지식이 서로 맞물려 순환합니다: " + ", ".join(self.name(c) for c in cyc))

    def name(self, cid):
        return self.new[cid]["title"] if cid in self.new else self.s.title(cid)

    def competencies_ids(self):
        for c in self.rows("competencies"):
            known = next((k for k, v in self.s.competencies.items() if k == c.get("competency_id") or norm(v["name"]) == norm(c["name"])), None)
            self.comp[c.get("ref") or c["name"]] = known or make_id("k", norm(c["name"]))

    def events(self):
        seen = {self.event_print(e) for e in self.s.events}
        known = {e["event_id"] for e in self.s.events}
        for i, e in enumerate(self.rows("learning_events")):
            path = f"learning_events.{i}"
            at = self.time(e["occurred_at"], path + ".occurred_at")
            comp = []
            for r in e.get("competency_refs") or []:
                k = self.comp.get(r) or (r if r in self.s.competencies else None)
                comp.append(k) if k else self.warn(path, f"역량 '{r}'을(를) 찾을 수 없어 연결하지 않았습니다.")
            rec = {"event_id": make_id("le", self.pid, i, e.get("ref")), "session_id": make_id("s", self.pkg["package_id"]), "event_type": e["event_type"], "occurred_at": at,
                   "concept_ids": self.cid_list(e.get("concept_refs"), path + ".concept_refs"), "observed_behavior": e["observed_behavior"], "interpretation": e.get("interpretation") or "",
                   "evidence_ids": self.eid_list(e.get("evidence_refs"), path + ".evidence_refs"), "competency_ids": comp, "ai_assistance": e.get("ai_assistance") or "unknown", "outcome": e.get("outcome"),
                   "corrects_event_id": e.get("corrects_event_id"), "public_summary": e.get("public_summary"), "review_status": "ai_draft", "visibility": "private",
                   "assessor": {"type": "ai", "model": self.session()["model"]}, "rubric_version": self.s.rubric["version"], "provenance": {"origin": "package", "session": self.session()}}
            if e.get("corrects_event_id") and e["corrects_event_id"] not in known:
                self.error(path, f"정정할 사건 '{e['corrects_event_id']}'이(가) 없습니다.")
            if e["event_type"] == "review" and not e.get("outcome"):
                self.warn(path, "복습 결과(outcome)가 없어 유지율 계산에는 들어가지 않습니다.")
            key = self.event_print(rec)
            if key in seen:
                self.warn(path, "이미 기록된 학습 사건이라 건너뜁니다.")
                continue
            seen.add(key)
            self.add("learning_events", rec, key=rec["event_id"], kind="event", summary=f"{EVENT_TYPES[e['event_type']]}: {e['observed_behavior'][:140]}", detail={"at": day(at), "concepts": [self.name(c) for c in rec["concept_ids"]]})

    @staticmethod
    def event_print(e):
        return sha([day(e["occurred_at"]), e["event_type"], sorted(e["concept_ids"]), norm(e["observed_behavior"])])

    def assessments(self):
        rb = self.s.rubric
        for i, a in enumerate(self.rows("assessments")):
            path = f"assessments.{i}"
            cid = self.cid(a["concept_ref"], path + ".concept_ref")
            at = self.time(a["assessed_at"], path + ".assessed_at")
            shared = self.eid_list(a.get("evidence_refs"), path + ".evidence_refs")
            if a.get("rubric_version") and a["rubric_version"] not in (rb["version"], "v" + rb["version"].lstrip("v"), rb["version"].lstrip("v")):
                self.error(path + ".rubric_version", f"이 작업공간의 rubric은 {rb['version']}입니다.")
            dims = {}
            for k, d in a["dimensions"].items():
                if not d or d.get("score") is None:
                    continue
                dp = f"{path}.dimensions.{k}"
                ids = self.eid_list(d.get("evidence_refs"), dp + ".evidence_refs") or shared
                evs = [self.evidence[x] for x in ids]
                if not ids:
                    self.error(dp, "점수에는 근거(evidence_refs)가 필요합니다. 근거가 없으면 null로 두세요.")
                elif d["score"] == 0 and not any(e["polarity"] in ("negative", "mixed") for e in evs):
                    self.error(dp, "0점은 모른다는 사실이나 오류가 실제로 관찰된 경우에만 씁니다. 확인하지 않았다면 null로 두세요.")
                else:
                    _, why = mastery.gate(k, d["score"], evs, rb)
                    if why:
                        self.warn(dp, f"독립 수행 근거가 없어 {round(d['score'])}점 대신 최대 {rb['assisted_cap']}점까지만 인정합니다.")
                dims[k] = {"score": d["score"], "assessor_confidence": d.get("confidence"), "rationale": d.get("rationale") or "", "evidence_ids": ids}
            if not cid or not dims:
                if cid:
                    self.warn(path, "점수가 있는 항목이 없어 평가를 기록하지 않습니다.")
                continue
            rec = {"assessment_id": make_id("a", self.pid, i, a.get("ref")), "concept_id": cid, "assessed_at": at, "rubric_version": rb["version"],
                   "assessor": {"type": (a.get("assessor") or {}).get("type") or "ai", "model": (a.get("assessor") or {}).get("model") or self.session()["model"]},
                   "dimensions": dims, "evidence_ids": shared, "change_explanation": a.get("change_explanation") or "", "uncertainty": a.get("uncertainty") or "", "proposed_level": a.get("proposed_level"),
                   "previous_assessment_id": (self.s.summary(cid)["points"] or [{}])[-1].get("assessment_id") if cid in self.s.notes else None, "supersedes": a.get("supersedes"), "visibility": "private"}
            if a.get("supersedes") and not any(x.get("assessment_id") == a["supersedes"] and x["concept_id"] == cid for x in self.s.assessments):
                self.error(path + ".supersedes", f"정정할 평가 '{a['supersedes']}'이(가) 이 개념에 없습니다.")
            same = lambda x: x.get("record") != "status" and x["concept_id"] == cid and x["assessed_at"] == at and {k: v["score"] for k, v in x["dimensions"].items()} == {k: v["score"] for k, v in dims.items()}
            if any(same(x) for x in self.s.assessments):
                self.warn(path, "이미 기록된 평가라 건너뜁니다.")
                continue
            key = f"assessment:{i}"
            change = {"key": key, "kind": "assessment", "concept_id": cid, "title": self.name(cid), "summary": f"평가: {self.name(cid)}", "assessment_id": rec["assessment_id"], "excludable": True, "excluded": key in self.exclude,
                      "detail": {"explanation": rec["change_explanation"], "dimensions": {k: {**v, "evidence": [self.evidence[x]["content"][:200] for x in v["evidence_ids"] if x in self.evidence]} for k, v in dims.items()}, "proposed_level": rec["proposed_level"], "at": at}}
            base = ((self.base or {}).get("concepts") or {}).get(cid)
            if base and cid in self.s.notes and (self.s.summary(cid)["points"] or [{}])[-1].get("assessment_id") != base.get("assessment"):
                self.warn(path, f"'{self.name(cid)}'에는 이 패키지를 만든 뒤 추가된 평가가 있습니다. 날짜 순서대로 합쳐집니다.")
            self.p.changes.append(change)
            if key not in self.exclude:
                self.add("assessments", rec)

    def rest(self):
        for i, p in enumerate(self.rows("profile_patch")):
            ids = self.eid_list(p.get("evidence_refs"), f"profile_patch.{i}.evidence_refs")
            if p["basis"] == "ai_inferred" and not ids:
                self.error(f"profile_patch.{i}", "AI 추정으로 프로필을 바꾸려면 근거가 필요합니다.")
            if (p["field"] in ("intro",)) != (p["op"] == "set"):
                self.error(f"profile_patch.{i}", "intro에는 set을, 나머지 항목에는 add 또는 remove를 쓰세요.")
            key = f"profile:{i}"
            self.p.changes.append({"key": key, "kind": "profile", "summary": f"프로필 {'추가' if p['op'] == 'add' else '삭제' if p['op'] == 'remove' else '변경'} · {vault.PROFILE_LABEL[p['field']]}: {p['value']}", "detail": {"basis": vault.BASIS_LABEL[p["basis"]]}, "excludable": True, "excluded": key in self.exclude})
            if key not in self.exclude:
                self.add("profile", {"patch_id": make_id("p", self.pid, i), "op": p["op"], "field": p["field"], "value": p["value"], "basis": p["basis"], "evidence_ids": ids})
        for i, q in enumerate(self.rows("questions")):
            path = f"questions.{i}"
            qid = q.get("question_id") if q.get("question_id") in self.s.questions else next((k for k, v in self.s.questions.items() if norm(v["text"]) == norm(q["text"])), None)
            old = self.s.questions.get(qid, {})
            rec = {"question_id": qid or make_id("q", norm(q["text"])), "text": q["text"], "status": q.get("status") or old.get("status") or "new", "importance": q.get("importance") or old.get("importance") or "medium",
                   "concept_ids": self.cid_list(q.get("concept_refs"), path + ".concept_refs") or old.get("concept_ids", []), "prerequisite_ids": self.cid_list(q.get("prerequisite_refs"), path + ".prerequisite_refs") or old.get("prerequisite_ids", []),
                   "next_step": q.get("next_step") or old.get("next_step"), "asked_at": old.get("asked_at") or (self.time(q["asked_at"], path) if q.get("asked_at") else self.at), "revision": old.get("revision", 0) + 1, "visibility": "private"}
            if old and all(old.get(k) == rec[k] for k in ("text", "status", "importance", "concept_ids", "next_step")):
                continue
            self.add("questions", rec, key=rec["question_id"], kind="question", summary=f"{'질문 갱신' if old else '새 질문'}: {q['text']}")
        for i, t in enumerate(self.rows("review_tasks")):
            cid = self.cid(t["concept_ref"], f"review_tasks.{i}.concept_ref")
            if not cid:
                continue
            rec = {"review_task_id": make_id("t", cid, norm(t["prompt"])), "concept_id": cid, "kind": t["kind"], "prompt": t["prompt"], "answer": t.get("answer"), "due": t.get("due"), "status": "open", "revision": 1}
            if rec["review_task_id"] not in self.s.review_tasks:
                self.add("review_tasks", rec, key=rec["review_task_id"], kind="review_task", summary=f"복습 질문({self.name(cid)}): {t['prompt'][:120]}")
        for i, g in enumerate(self.rows("growth_drafts")):
            path, key = f"growth_drafts.{i}", f"growth:{i}"
            gid = make_id("g", self.pid, i, g["title"])
            date = day(self.time(g["date"], path + ".date")) if g.get("date") else day(self.pkg["created_at"])
            meta = {"id": gid, "kind": g["kind"], "title": g["title"], "date": date, "period_start": day((g.get("period") or {}).get("start")) or None, "period_end": day((g.get("period") or {}).get("end")) or None,
                    "concepts": self.cid_list(g.get("concept_refs"), path + ".concept_refs"), "evidence_ids": self.eid_list(g.get("evidence_refs"), path + ".evidence_refs"), "authored_by": "ai", "model": self.session()["model"],
                    "review_status": "ai_draft", "uncertainties": g.get("uncertainties") or [], "visibility": "private", "created_at": self.at, "updated_at": self.at, "schema_version": "1.0"}
            self.p.changes.append({"key": key, "kind": "growth", "summary": f"{GROWTH_KIND[g['kind']]} 초안: {g['title']}", "detail": {"body": g["body"]}, "excludable": True, "excluded": key in self.exclude})
            if key not in self.exclude:
                self.p.ops.append(("growth", {"meta": meta, "body": g["body"].strip() + "\n"}))
        for i, c in enumerate(self.rows("competencies")):
            path, kid = f"competencies.{i}", self.comp[c.get("ref") or c["name"]]
            old = self.s.competencies.get(kid, {})
            rec = {"competency_id": kid, "name": c["name"], "name_en": c.get("name_en") or old.get("name_en"), "description": c.get("description") or old.get("description") or "",
                   "concept_ids": sorted({*old.get("concept_ids", []), *self.cid_list(c.get("concept_refs"), path + ".concept_refs")}), "evidence_ids": sorted({*old.get("evidence_ids", []), *self.eid_list(c.get("evidence_refs"), path + ".evidence_refs")}),
                   "independence": c.get("independence") or old.get("independence") or "unknown", "last_verified_at": c.get("last_verified_at") or old.get("last_verified_at"), "basis": c.get("basis") or old.get("basis") or "ai_assessment", "revision": old.get("revision", 0) + 1, "visibility": "private"}
            if not rec["evidence_ids"] and rec["basis"] != "self_report":
                self.error(path, "역량에는 근거가 필요합니다. 본인이 말한 내용뿐이라면 basis를 self_report로 하세요.")
            self.add("competencies", rec, key=kid, kind="competency", summary=f"역량: {c['name']}")
        for i, p in enumerate(self.rows("projects")):
            path = f"projects.{i}"
            pid = p.get("project_id") if p.get("project_id") in self.s.projects else next((k for k, v in self.s.projects.items() if norm(v["name"]) == norm(p["name"])), None)
            old = self.s.projects.get(pid, {})
            rec = {"project_id": pid or make_id("j", norm(p["name"])), **{k: p.get(k) or old.get(k) for k in ("name", "problem", "role", "performed", "ai_contribution", "result", "limits")}, "ai_assistance": p.get("ai_assistance") or old.get("ai_assistance") or "unknown",
                   "links": p.get("links") or old.get("links") or [], "concept_ids": sorted({*old.get("concept_ids", []), *self.cid_list(p.get("concept_refs"), path + ".concept_refs")}),
                   "evidence_ids": sorted({*old.get("evidence_ids", []), *self.eid_list(p.get("evidence_refs"), path + ".evidence_refs")}), "period": p.get("period") or old.get("period"), "revision": old.get("revision", 0) + 1, "visibility": "private"}
            self.add("projects", rec, key=rec["project_id"], kind="project", summary=f"프로젝트: {p['name']}")
        for i, r in enumerate(self.rows("sources")):
            if r.get("url") and not re.match(r"https?://", r["url"]):
                self.error(f"sources.{i}.url", "http 또는 https 주소만 쓸 수 있습니다.")
                continue
            sid = make_id("src", r.get("url") or norm(r["title"]))
            if sid not in self.s.sources:
                self.add("sources", {"source_id": sid, "title": r["title"], "url": r.get("url"), "concept_ids": self.cid_list(r.get("concept_refs"), f"sources.{i}.concept_refs"), "note": r.get("note"), "revision": 1}, key=sid, kind="source", summary=f"출처: {r['title']}")


# ---------- 반영 ----------
def write_plan(tx, state: State, plan: Plan):
    at, touched = now_iso(tx.tz), {}
    for op, data in plan.ops:
        if op == "concept_new":
            note = vault.new_concept(tx, data["id"], data["title"], slug=data["slug"], title_en=data["title_en"], aliases=data["aliases"], domain=data["domain"], tags=data["tags"], description=data["description"], sections=data["sections"], at=at)
            tx.write(note.rel, note.text())
            touched[data["id"]] = set(data["sections"])
        elif op in ("section", "meta"):
            note = state.notes[data["cid"]]
            save_version(tx, note)
            if op == "section":
                note.set_section(data["key"], data["text"])
                if not data["owned"]:
                    touched.setdefault(data["cid"], set()).add(data["key"])
            else:
                note.meta.update(data["meta"])
            note.meta["updated_at"] = at
            tx.write(note.rel, note.text())
        elif op == "growth":
            meta = data["meta"]
            rel = vault.unique_rel(tx, GROWTH, f"{meta['date']} {meta['title']}")
            tx.write(rel, Note(rel, meta, data["body"]).text())
            tx.write(f"archive/ai_originals/{meta['id']}.md", data["body"])
    for name, recs in plan.ledger.items():
        ledger.append(tx, name, *recs)
    vault.remember_ai_sections(tx, State(tx), touched)


def save_version(tx, note: Note):
    text = tx.ws.read_text(note.rel)
    if text is not None:
        stamp = re.sub(r"[^0-9]", "", now_iso(tx.tz)[:19])
        rel = f"archive/note_versions/{note.meta['id']}/{stamp}-{sha(text)[:6]}.md"
        if tx.read_text(rel) is None:
            tx.write(rel, text)


def preview(ws: Workspace, raw: str, choices=None, exclude=()) -> dict:
    """아무것도 저장하지 않고, 실제 반영과 같은 코드로 결과를 계산한다."""
    from .workspace import Tx

    tx = Tx(ws, "preview")
    vault.sync(tx)
    state = State(tx)
    vault.guard(state)
    plan = build_plan(state, raw, choices, exclude)
    if plan.status == "ready":
        before = {c["concept_id"]: state.summary(c["concept_id"]) for c in plan.changes if c["kind"] == "assessment" and c["concept_id"] in state.notes}
        write_plan(tx, state, plan)
        after = State(tx)
        for c in plan.changes:
            if c["kind"] == "assessment":
                b, a = before.get(c["concept_id"]), after.summary(c["concept_id"])
                pick = lambda s: None if s is None else {k: s[k] for k in ("level", "score", "provisional", "coverage", "confidence", "status", "dimensions")}
                c["before"], c["after"] = pick(b), pick(a)
                if c["detail"]["proposed_level"] and c["detail"]["proposed_level"] > a["level"] and not c["excluded"]:
                    plan.warnings.append(err(c["key"], f"'{c['title']}': AI는 {c['detail']['proposed_level']}을 제안했지만 행동 근거로 확인되는 단계는 {a['level']}입니다."))
    return plan.public()


def apply(ws: Workspace, raw: str, token: str | None = None, choices=None, exclude=()) -> dict:
    with ws.lock():
        ws.recover()
    probe = build_plan(State(ws), raw, choices, exclude)
    if probe.status == "invalid":
        quarantine(ws, raw, probe.errors)
        return probe.public()
    if probe.status == "duplicate":
        return probe.public()
    backup.create(ws, "auto-import")
    with ws.transaction(f"import {probe.package['package_id']}") as tx:
        vault.sync(tx)
        state = State(tx)
        vault.guard(state)
        plan = build_plan(state, raw, choices, exclude)
        if plan.status != "ready":
            raise EpistemeError("반영 직전에 상태가 바뀌었습니다.", "미리보기를 다시 열어 확인하세요.", plan.errors)
        if token and token != plan.token:
            raise EpistemeError("미리보기 이후 노트나 기록이 바뀌었습니다. 아직 아무것도 반영하지 않았습니다.", "미리보기를 새로 고쳐 다시 확인한 뒤 반영하세요.")
        write_plan(tx, state, plan)
        pid = plan.package["package_id"]
        counts: dict[str, int] = {}
        for c in plan.changes:
            if not c.get("excluded"):
                counts[c["kind"]] = counts.get(c["kind"], 0) + 1
        ledger.append(tx, "packages", {"package_id": pid, "sha": plan.sha, "status": "applied", "counts": counts, "decisions": {d["id"]: d["value"] for d in plan.decisions}, "excluded": sorted(exclude or []),
                                       "base_revision": plan.package.get("base_revision"), "session": plan.package.get("source_session"), "created_at": plan.package["created_at"]})
        tx.write(f"archive/applied/{filename(pid)}.json", dump_json(plan.package))
        for rel in tx.list("inbox", ".json"):
            if "quarantine" not in rel and sha(tx.read_text(rel)) == sha(raw):
                tx.delete(rel)
        info = vault.rebuild(tx)
    ws.log("import", f"패키지를 반영했습니다: {pid}", counts=counts)
    return {**plan.public(), "status": "applied", "counts": counts, "messages": info["messages"], "auto_conflicts": info["auto_conflicts"]}


def quarantine(ws: Workspace, raw: str, errors) -> str:
    """잘못된 입력은 해석하지 않고 원문 그대로 격리한다."""
    name = f"inbox/quarantine/{sha(raw)[:12]}"
    with ws.transaction("quarantine") as tx:
        tx.write(name + ".txt", raw)
        tx.write(name + ".errors.json", dump_json({"at": now_iso(ws.tz), "errors": errors}))
    ws.log("quarantine", "검증에 실패한 패키지를 격리했습니다.", file=name + ".txt")
    return name


def reject(ws: Workspace, raw: str, reason: str = ""):
    try:
        pkg = extract_json(raw)
        pid = str(pkg.get("package_id") or "unknown")
    except Invalid:
        pid = "unknown"
    with ws.transaction("reject") as tx:
        tx.write(f"archive/rejected/{filename(pid)}-{sha(raw)[:8]}.txt", raw)
        ledger.append(tx, "packages", {"package_id": pid, "sha": sha(raw), "status": "rejected", "reason": reason})
        for rel in tx.list("inbox", ".json"):
            if "quarantine" not in rel and sha(tx.read_text(rel)) == sha(raw):
                tx.delete(rel)
