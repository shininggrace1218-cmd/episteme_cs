"""공개 정적 사이트 생성기. public-content/와 public-data/만 읽는다. 비공개 작업공간은 알지 못한다."""
from __future__ import annotations

import html
import json
import math
import re
import shutil
import time
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

from .growth import DEFINITIONS
from .mastery import LEVEL_STATE, LEVELS, STATES, rubric
from .notes import HEADING, Note
from .render import plain, render
from .state import DOMAINS, EVENT_TYPES, RELATIONS, domain_name
from .util import REPO_ROOT, EpistemeError, canonical, day, dump_json, load_json, parse_time, sha

NAV = [("atlas/", "지식 지도"), ("tree/", "지식 트리"), ("analytics/", "성장 분석"), ("journal/", "성장 기록"), ("timeline/", "타임라인"), ("library/", "교과서"),
       ("questions/", "질문"), ("projects/", "프로젝트"), ("about/", "소개"), ("data/", "데이터")]
ASSIST = {"none": "도움 없음", "hint": "힌트만 받음", "guided": "단계별 안내를 받음", "substantial": "AI가 상당 부분 수행", "full": "AI가 대부분 수행", "unknown": "AI 도움 정도 미확인"}
EVIDENCE = {"user_statement": "발언", "user_explanation": "직접 설명", "quiz_answer": "검증 답변", "test_result": "테스트 결과", "project_artifact": "프로젝트 산출물", "external_certification": "외부 인증", "self_report": "본인 보고", "ai_observation": "AI 관찰"}
VERIFY = {"unverified": "검증 안 됨", "ai_checked": "AI가 확인", "test_verified": "테스트로 확인", "external_verified": "외부 기관이 확인"}
BASIS = {"ai_assessment": "AI 평가", "self_report": "본인 보고", "external_certification": "외부 인증"}
GROWTH = {"observation": "관찰 기록", "essay": "에세이", "report_monthly": "월간 보고서", "report_quarterly": "분기 보고서", "report_annual": "연간 보고서"}
QSTATUS = {"new": "새 질문", "in_progress": "살펴보는 중", "resolved": "해결", "on_hold": "보류"}
IMPORTANCE = {"high": "높음", "medium": "보통", "low": "낮음"}
PROFILE = {"intro": "소개", "background": "배경", "interests": "관심 분야", "goals": "목표", "confirmed_competencies": "확인된 역량", "unverified_areas": "아직 확인되지 않은 영역", "learning_traits": "학습 특성", "recent_changes": "최근 변화", "key_questions": "주요 질문", "priority_gaps": "우선 학습 공백", "preferences": "설명 방식 선호"}


# ---------- 도형 ----------
def glyph(state: str, coverage: float = 0, review: bool = False, size: int = 24, label: bool = True) -> Markup:
    """측량 표식. 안쪽 색의 깊이 = 단계, 바깥 호 = 확인 범위, 깃발 = 복습 필요. 미확인은 점선으로 비워 둔다."""
    text = STATES[state] + (f", 확인 범위 {round(coverage * 100)}%" if coverage else "") + (", 복습 필요" if review else "")
    c = 2 * math.pi * 10
    body = f'<circle class="g-track{" g-dashed" if state == "unknown" else ""}" cx="12" cy="12" r="10"/>'
    if coverage:
        body += f'<circle class="g-arc" cx="12" cy="12" r="10" stroke-dasharray="{coverage * c:.2f} {c:.2f}" transform="rotate(-90 12 12)"/>'
    if state == "misconception":
        body += '<path class="g-hazard" d="M8 8l8 8M16 8l-8 8"/>'
    elif state != "unknown":
        body += f'<circle class="g-{state}" cx="12" cy="12" r="6.4"/>'
    if review:
        body += '<path class="g-flag" d="M17 0h7v7z"/>'
    aria = f'role="img" aria-label="{text}"' if label else 'aria-hidden="true"'
    return Markup(f'<svg class="glyph" width="{size}" height="{size}" viewBox="0 0 24 24" {aria}>{body}</svg>')


def history_chart(points: list[dict]) -> Markup:
    """이해도 이력. 평가 범위가 같은 구간만 실선으로 잇고, 종합 점수가 없는 평가는 빈 원으로 둔다."""
    pts = [(parse_time(p["assessed_at"]), p["score"] if p["score"] is not None else p["provisional"], p) for p in points]
    pts = [p for p in pts if p[1] is not None]
    if not pts:
        return Markup("")
    W, H, L, R, T, B = 640, 240, 36, 48, 16, 30
    t0, t1 = pts[0][0].timestamp(), pts[-1][0].timestamp()
    X = lambda t: (L + W - R) / 2 if t1 == t0 else L + (t.timestamp() - t0) / (t1 - t0) * (W - L - R)
    Y = lambda v: T + (100 - v) / 100 * (H - T - B)
    out = [f'<line class="grid" x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/><text class="tick" x="{L - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{v}</text>' for v in (0, 25, 50, 75, 100)]
    for a, b in zip(pts, pts[1:]):
        out.append(f'<line class="series{"" if b[2]["comparable_with_previous"] else " loose"}" x1="{X(a[0]):.1f}" y1="{Y(a[1]):.1f}" x2="{X(b[0]):.1f}" y2="{Y(b[1]):.1f}"/>')
    for t, v, p in pts:
        tip = f"{day(p['assessed_at'])} · {p['level']} · {round(v)}{' 잠정' if p['score'] is None else ''} · 확인 범위 {round(p['coverage'] * 100)}% · 신뢰도 {round((p['confidence'] or 0) * 100)}%"
        out.append(f'<g class="pt" tabindex="0" data-tip="{html.escape(tip)}"><circle class="hit" cx="{X(t):.1f}" cy="{Y(v):.1f}" r="16"/><circle class="dot{" hollow" if p["score"] is None else ""}" cx="{X(t):.1f}" cy="{Y(v):.1f}" r="5"/><title>{html.escape(tip)}</title></g>')
    out.append(f'<text class="end" x="{X(pts[-1][0]) + 12:.1f}" y="{Y(pts[-1][1]) + 5:.1f}">{round(pts[-1][1])}</text>')
    ends = [(pts[0][0], "start" if t1 != t0 else "middle")] + ([(pts[-1][0], "end")] if t1 != t0 else [])
    out += [f'<text class="tick" x="{X(t):.1f}" y="{H - 8}" text-anchor="{a}">{t.date().isoformat()}</text>' for t, a in ends]
    return Markup(f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="AI 추정 이해도 이력, 최근 값 {round(pts[-1][1])}">{"".join(out)}</svg>')


def score_text(a) -> str:
    if a["score"] is not None:
        return f"{round(a['score'])}" + (" (잠정)" if a.get("status") == "provisional" else "")
    if a.get("provisional") is not None:
        return f"종합 없음 (확인한 항목 평균 {round(a['provisional'])})"
    return "미확인"


def pct(v) -> str:
    return "미확인" if v is None else f"{round(v * 100)}%"


# ---------- 자료 읽기 ----------
class Public:
    def __init__(self, repo: Path):
        d = repo / "public-data"
        if not (d / "data_manifest.json").is_file():
            raise EpistemeError("공개 자료가 없습니다.", "python -m episteme publish 로 먼저 공개 자료를 만드세요.")
        J = lambda n: load_json(d / n)
        L = lambda n: [json.loads(x) for x in (d / n).read_text(encoding="utf-8").splitlines() if x]
        self.manifest, self.graph = J("data_manifest.json"), J("knowledge_graph.json")
        self.index = {c["id"]: c for c in J("knowledge_index.json")["concepts"]}
        self.profile, self.competencies, self.projects = J("profile.json"), J("competencies.json")["competencies"], J("projects.json")["projects"]
        self.evidence = {e["evidence_id"]: e for e in J("evidence_index.json")["evidence"]}
        self.questions = J("open_questions.json")["questions"]
        self.events, rows = L("learning_events.jsonl"), L("assessment_history.jsonl")
        self.points = {}
        self.fixes = {}
        for r in rows:
            (self.points if r["record"] == "assessment" else self.fixes).setdefault(r["concept_id"], []).append(r)
        self.nodes = {n["id"]: n for n in self.graph["nodes"]}
        self.edges = self.graph["edges"]
        now = datetime.now(timezone.utc)
        self.concepts = {}
        for p in sorted((repo / "public-content" / "concepts").glob("*.md")):
            n = Note.parse(p.name, p.read_text(encoding="utf-8"))
            cid = n.meta["id"]
            a = self.nodes[cid]["assessment"]
            due = bool(a["review_due"]) and parse_time(a["review_due"]) <= now
            self.concepts[cid] = {**n.meta, "note": n, "raw": n.sections(), "assessment": a, "node": self.nodes[cid], "state": LEVEL_STATE[a["level"]], "review": due, "url": f"concepts/{n.meta['slug']}/",
                                  "glyph": glyph(LEVEL_STATE[a["level"]], a["coverage"] or 0, due)}
        self.growth = []
        for p in sorted((repo / "public-content" / "growth").glob("*.md")) if (repo / "public-content" / "growth").is_dir() else []:
            n = Note.parse(p.name, p.read_text(encoding="utf-8"))
            self.growth.append({**n.meta, "body": n.body, "url": f"journal/{n.meta['slug']}/", "excerpt": plain(n.body)[:140]})
        self.growth.sort(key=lambda g: (str(g["date"]), g["id"]), reverse=True)
        self.by_slug = {c["slug"]: c for c in self.concepts.values()}
        self.pre, self.post, self.rel, self.events_of = ({c: [] for c in self.concepts} for _ in range(4))
        for e in self.edges:
            if e["relation_type"] == "prerequisite_of":
                self.pre[e["target_id"]].append(e["source_id"])
                self.post[e["source_id"]].append(e["target_id"])
            else:
                self.rel[e["source_id"]].append(e)
                self.rel[e["target_id"]].append(e)
        for e in self.events:
            for c in e["concept_ids"]:
                self.events_of[c].append(e)
        self.depth = {}
        for c in self.concepts:
            self._depth(c, frozenset())

    def _depth(self, c, seen):
        if c not in self.depth:
            if c in seen:
                return 0
            self.depth[c] = max((self._depth(p, seen | {c}) + 1 for p in self.pre[c]), default=0)
        return self.depth[c]

    def ordered(self, ids):
        return sorted(ids, key=lambda c: (self.depth[c], self.concepts[c]["title"]))

    def domains(self):
        out = {}
        for c in self.concepts.values():
            out.setdefault(c["domain"], []).append(c["id"])
        return {d: self.ordered(ids) for d, ids in sorted(out.items(), key=lambda x: list(DOMAINS).index(x[0]))}


# ---------- 빌드 ----------
def build(repo: Path, out: Path, base_url: str | None = None) -> dict:
    t0 = time.perf_counter()
    cfg = load_json(REPO_ROOT / "site" / "site.config.json")
    base = (base_url or cfg["base_url"]).rstrip("/") + "/"
    if not urlparse(base).scheme.startswith("http"):
        raise EpistemeError("base URL은 http(s) 주소여야 합니다.")
    pub = Public(repo)
    if out.exists():
        if not (out / ".episteme-site").exists() and any(out.iterdir()):
            raise EpistemeError(f"다른 파일이 있는 폴더에는 만들지 않습니다: {out}")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / ".episteme-site").write_text("generated\n")
    (out / ".nojekyll").write_text("")
    shutil.copytree(REPO_ROOT / "site" / "static", out / "assets")
    asset_v = sha("".join(sha(p.read_bytes()) for p in sorted((out / "assets").rglob("*.*")) if p.suffix in (".css", ".js")))[:8]
    env = Environment(loader=FileSystemLoader(REPO_ROOT / "site" / "templates"), autoescape=select_autoescape(["html"]), undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    env.policies["json.dumps_kwargs"] = {"ensure_ascii": False}
    env.filters.update(day=day, score_short=lambda a: score_text(a).split(" (확인")[0], score=score_text, pct=pct, md=lambda t, root="", **k: Markup(render(t or "", linker(pub, root), **k)), plain=plain)
    env.globals.update(glyph=glyph, LEVELS=LEVELS, STATES=STATES, ASSIST=ASSIST, EVIDENCE=EVIDENCE, VERIFY=VERIFY, BASIS=BASIS, GROWTH=GROWTH, QSTATUS=QSTATUS, IMPORTANCE=IMPORTANCE, EVENTS=EVENT_TYPES, RELATIONS=RELATIONS, PROFILE=PROFILE,
                       HEADING=HEADING, domain_name=domain_name, DOMAINS=DOMAINS, rubric=rubric("v1"), DEFINITIONS=DEFINITIONS, cfg=cfg, NAV=NAV, pub=pub, asset_v=asset_v, revision=pub.manifest["revision"], generated_at=pub.manifest["generated_at"])
    pages: list[tuple[str, str]] = []
    search: list[dict] = []

    def page(path, template, title, desc="", *, jsonld=None, root=None, listed=True, find=None, **ctx):
        depth = path.count("/")
        root = root if root is not None else "../" * depth
        ld = Markup(json.dumps(jsonld, ensure_ascii=False).replace("<", "\\u003c")) if jsonld else None
        text = env.get_template(template).render(root=root or "./", path=path, title=title, desc=desc or cfg["description"], canonical=urljoin(base, path), jsonld=ld, **ctx)
        target = out / path / "index.html" if path == "" or path.endswith("/") else out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        if listed:
            pages.append((path, ctx.get("lastmod") or pub.manifest["generated_at"]))
        if find:
            search.append({"t": title, "u": path, "k": find[0], "a": find[1], "x": find[2][:1200]})

    site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": cfg["name"], "url": base, "description": cfg["description"], "inLanguage": "ko"}
    domains = pub.domains()
    assessed = [c for c in pub.concepts.values() if pub.points.get(c["id"])]
    recent = sorted(assessed, key=lambda c: c["assessment"]["last_verified"], reverse=True)[:6]
    counts = {s: sum(c["state"] == s for c in pub.concepts.values()) for s in STATES}
    page("", "home.html", cfg["name"], jsonld=site_ld, domains=domains, recent=recent, counts=counts, assessed=assessed)
    page("atlas/", "atlas.html", "지식 지도", "개념 사이의 관계와 이해 상태를 그래프와 표로 살펴봅니다.", domains=domains)
    page("tree/", "tree.html", "지식 트리", "분야별 계층과 선수 지식 순서로 개념을 찾습니다.", domains=domains, **tree_data(pub, domains))
    page("analytics/", "analytics.html", "성장 분석", "검증 범위, 이해도 변화, 복습과 자기 교정을 정의와 함께 보여줍니다.", domains=domains)
    page("journal/", "journal.html", "성장 기록", "공개를 승인한 에세이와 관찰, 기간 보고서입니다.")
    page("timeline/", "timeline.html", "타임라인", "질문, 오개념, 교정, 재평가를 시간 순서로 봅니다.")
    page("projects/", "projects.html", "프로젝트와 근거", "직접 한 일, AI의 도움, 결과와 한계를 나누어 적습니다.")
    page("questions/", "questions.html", "아직 답하지 못한 질문", "풀리지 않은 질문과 다음에 할 일입니다.")
    person = person_ld(pub, base)
    page("about/", "about.html", "소개", "공개한 배경, 검증된 역량, 평가 방법을 안내합니다.", jsonld=person, assessed=assessed)
    dataset = {"@context": "https://schema.org", "@type": "Dataset", "name": "EPISTEME 공개 학습 데이터", "description": pub.manifest["limitations"], "url": urljoin(base, "data/"), "dateModified": pub.manifest["generated_at"], "version": pub.manifest["revision"], "inLanguage": "ko",
               "distribution": [{"@type": "DataDownload", "encodingFormat": f["media_type"], "contentUrl": urljoin(base, served(f["path"]))} for f in pub.manifest["files"] if f["path"].startswith("public-data/")]}
    page("data/", "data.html", "데이터와 평가 방법", "공개 데이터 파일, 스키마, 점수의 정의와 한계입니다.", jsonld=dataset, files=[{**f, "url": served(f["path"])} for f in pub.manifest["files"] if f["path"].startswith("public-data/")])
    page("library/", "library.html", "개인 교과서", "개념 노트를 배우는 순서로 엮은 분야별 교과서입니다.", domains=domains)
    for d, ids in domains.items():
        items = [pub.concepts[c] for c in ids]
        page(f"library/{d}/", "textbook.html", f"{domain_name(d)} 교과서", f"{domain_name(d)}의 개념 {len(ids)}개를 선수 지식 순서로 엮었습니다.", domain=d, items=items, chapters=chapters(pub, ids), find=("교과서", "", domain_name(d)))
        write(out, f"library/{d}/{d}-textbook.md", textbook_md(pub, d, ids))
    for c in pub.concepts.values():
        cid = c["id"]
        pts = pub.points.get(cid, [])
        ev_ids = c["node"].get("evidence_ids", [])
        rel = pub.rel[cid]
        evs = sorted(pub.events_of[cid], key=lambda e: e["occurred_at"], reverse=True)
        ld = {"@context": "https://schema.org", "@type": "DefinedTerm", "name": c["title"], "alternateName": [x for x in [c["title_en"], *c["aliases"]] if x], "description": c["description"], "url": urljoin(base, c["url"]), "inDefinedTermSet": urljoin(base, "tree/")}
        page(c["url"], "concept.html", c["title"], c["description"], jsonld=ld, c=c, points=pts, chart=history_chart(pts), fixes=pub.fixes.get(cid, []), evidence=sorted((pub.evidence[i] for i in ev_ids), key=lambda e: e["occurred_at"], reverse=True), events=evs, relations=rel, pre=pub.pre[cid], post=pub.post[cid],
             essays=[g for g in pub.growth if cid in g["concept_ids"]], questions=[q for q in pub.questions if cid in q["concept_ids"]], lastmod=c["updated_at"], big=glyph(c["state"], c["assessment"]["coverage"] or 0, c["review"], 72),
             find=(domain_name(c["domain"]), " ".join([c["title_en"] or "", *c["aliases"]]), c["description"] + " " + " ".join(plain(v) for v in c["raw"].values())))
    for i, g in enumerate(pub.growth):
        ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": g["title"], "datePublished": day(g["date"]), "url": urljoin(base, g["url"]), "inLanguage": "ko", "creativeWorkStatus": "AI-assisted, reviewed by the author"}
        page(g["url"], "entry.html", g["title"], g["excerpt"], jsonld=ld, g=g, newer=pub.growth[i - 1] if i else None, older=pub.growth[i + 1] if i + 1 < len(pub.growth) else None, lastmod=day(g["date"]), find=(GROWTH[g["kind"]], day(g["date"]), plain(g["body"])))
    for q in pub.questions:
        search.append({"t": q["text"], "u": f"questions/#{q['question_id']}", "k": "질문", "a": "", "x": q.get("next_step") or ""})
    for p in pub.projects:
        search.append({"t": p["name"], "u": f"projects/#{p['project_id']}", "k": "프로젝트", "a": "", "x": plain(" ".join(str(p.get(k) or "") for k in ("problem", "performed", "result")))})
    page("404.html", "404.html", "페이지를 찾을 수 없습니다", root=urlparse(base).path, listed=False)

    # 기계용 자료
    for f in pub.manifest["files"]:
        dst = out / served(f["path"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / f["path"], dst)
    write(out, "data/data_manifest.json", dump_json({**pub.manifest, "site_url": base, "files": [{**f, "url": urljoin(base, served(f["path"]))} for f in pub.manifest["files"]]}))
    for p in (REPO_ROOT / "schemas" / "public").glob("*.json"):
        write(out, f"data/schemas/{p.name}", p.read_text(encoding="utf-8"))
    write(out, "data/schemas/rubric-v1.json", (REPO_ROOT / "schemas" / "rubrics" / "rubric-v1.json").read_text(encoding="utf-8"))
    write(out, "data/DATA_SCHEMA.md", (REPO_ROOT / "docs" / "03_DATA_SCHEMA.md").read_text(encoding="utf-8") if (REPO_ROOT / "docs" / "03_DATA_SCHEMA.md").is_file() else "")
    write(out, "assets/search_index.json", canonical(search))
    write(out, "llms.txt", llms(pub, cfg, base, domains))
    write(out, "feed.xml", feed(pub, cfg, base))
    write(out, "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{html.escape(urljoin(base, p))}</loc><lastmod>{day(m)}</lastmod></url>\n" for p, m in pages) + "</urlset>\n")
    write(out, "robots.txt", f"User-agent: *\nAllow: /\nSitemap: {urljoin(base, 'sitemap.xml')}\n")
    return {"pages": len(pages) + 1, "seconds": round(time.perf_counter() - t0, 2), "base_url": base}


def served(path: str) -> str:
    return path.replace("public-data/", "data/", 1).replace("public-content/", "content/", 1)


def write(out: Path, rel: str, text: str):
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def linker(pub, root):
    return lambda name: (root + pub.by_slug[name]["url"]) if name in pub.by_slug else None


def tree_data(pub, domains):
    kids, parents = {}, {}
    for e in sorted(pub.edges, key=lambda e: (e.get("created_at") or "", e["edge_id"])):
        if RELATIONS[e["relation_type"]].get("hierarchy"):
            parents.setdefault(e["source_id"], []).append(e["target_id"])
    primary = {}
    for c, ps in parents.items():  # 첫 부모 아래에만 펼치고, 나머지는 '다른 상위'로 알린다. 순환은 끊는다.
        for p in ps:
            x, ok = p, True
            while x in primary:
                x = primary[x]
                if x == c:
                    ok = False
                    break
            if ok and p != c:
                primary[c] = p
                break
    for c, p in primary.items():
        kids.setdefault(p, []).append(c)
    roots = {d: [c for c in ids if c not in primary] for d, ids in domains.items()}
    goals = pub.ordered([c for c in pub.concepts if not pub.post[c] and pub.pre[c]])[::-1]
    shown: set[str] = set()

    def need(c, path):  # 같은 개념은 한 번만 펼친다. 그러지 않으면 관계가 많을 때 페이지가 폭발적으로 커진다.
        again = c in shown and bool(pub.pre[c])
        shown.add(c)
        return {"id": c, "again": again, "kids": [] if again else [need(p, path | {c}) for p in pub.ordered(pub.pre[c]) if p not in path]}

    return {"needs": [need(g, frozenset()) for g in goals], "kids": {k: pub.ordered(v) for k, v in kids.items()}, "roots": roots, "parents": parents, "primary": primary}


def chapters(pub, ids):
    return [{"n": i, "depth": pub.depth[c], "c": pub.concepts[c]} for i, c in enumerate(ids, 1)]


def split_checks(text: str):
    """검증 질문과 정답을 나눈다."""
    out = []
    for block in re.split(r"\n(?=\*\*\[)", text or ""):
        m = re.match(r"\*\*\[([^\]]+)\]\*\*\s*(.+?)\n+>\s*\[!answer\][+-]?[^\n]*\n((?:>.*\n?)+)", block.strip() + "\n", re.S)
        if m:
            out.append({"kind": m.group(1), "q": m.group(2).strip(), "a": re.sub(r"^> ?", "", m.group(3), flags=re.M).strip()})
    return out


def textbook_md(pub, d, ids) -> str:
    L = [f"# {domain_name(d)} 개인 교과서", "", f"데이터 버전 {pub.manifest['revision']}, 생성 {day(pub.manifest['generated_at'])}. AI가 작성을 도왔다.", ""]
    for i, c in enumerate(ids, 1):
        x = pub.concepts[c]
        L += [f"## {i}. {x['title']}" + (f" ({x['title_en']})" if x["title_en"] and x["title_en"] != x["title"] else ""), ""]
        for k, h in HEADING.items():
            if x["raw"].get(k):
                L += [f"### {h}", "", re.sub(r"\[\[[^\]|]+\|([^\]]+)\]\]", r"\1", x["raw"][k]), ""]
    return "\n".join(L)


def person_ld(pub, base):
    """승인한 프로필이 있을 때만 사람 정보를 표시한다."""
    if not pub.profile["published"]:
        return {"@context": "https://schema.org", "@type": "AboutPage", "url": urljoin(base, "about/"), "name": "EPISTEME 소개"}
    p = pub.profile["profile"]
    person = {"@type": "Person"}
    if p.get("intro"):
        person["description"] = p["intro"]["value"]
    if p.get("interests"):
        person["knowsAbout"] = [i["value"] for i in p["interests"]]
    return {"@context": "https://schema.org", "@type": "ProfilePage", "url": urljoin(base, "about/"), "mainEntity": person}


def llms(pub, cfg, base, domains) -> str:
    u = lambda p: urljoin(base, p)
    L = [f"# {cfg['name']}", "", f"> {cfg['description']}. AI와 사람이 함께 읽을 수 있도록 같은 원본에서 만든 글, 지식 그래프, 구조화 데이터를 제공한다.", "",
         "이해도 값은 AI가 관찰 근거로 추정한 것이다. 공인 자격이나 객관적 측정이 아니다. null은 0점이 아니라 미확인이다. AI의 도움을 받아 만든 결과는 독립 수행과 구분해 기록한다. 이 파일은 안내일 뿐이며 특정한 해석을 요구하지 않는다.", "",
         f"현재 공개 개념 {len(pub.concepts)}개, 그중 평가된 개념 {len(pub.points)}개. 데이터 버전 {pub.manifest['revision']}, 생성 {pub.manifest['generated_at']}.", "", "## 먼저 읽을 것", "",
         f"- [데이터 목록]({u('data/data_manifest.json')}): 파일, checksum, 라이선스, 한계", f"- [데이터 정의]({u('data/DATA_SCHEMA.md')}): 필드와 null, 점수, 신뢰도의 의미", f"- [개념 색인]({u('data/knowledge_index.json')}): 모든 공개 개념과 현재 상태", "", "## 구조화 데이터", "",
         f"- [지식 그래프]({u('data/knowledge_graph.json')}): 노드와 의미 관계", f"- [평가 이력]({u('data/assessment_history.jsonl')}): 상승, 하락, 정정", f"- [학습 사건]({u('data/learning_events.jsonl')}): 질문, 오개념, 교정, 적용",
         f"- [근거 요약]({u('data/evidence_index.json')})", f"- [프로필]({u('data/profile.json')})", f"- [역량]({u('data/competencies.json')})", f"- [프로젝트]({u('data/projects.json')})", f"- [질문]({u('data/open_questions.json')})", "", "## 사람용 페이지", "",
         f"- [지식 지도]({u('atlas/')})", f"- [성장 기록]({u('journal/')})", f"- [데이터와 평가 방법]({u('data/')})"]
    L += [f"- [{domain_name(d)} 교과서]({u(f'library/{d}/')})" for d in domains]
    return "\n".join(L) + "\n"


def feed(pub, cfg, base) -> str:
    items = "".join(f"<item><title>{html.escape(g['title'])}</title><link>{html.escape(urljoin(base, g['url']))}</link><guid isPermaLink=\"true\">{html.escape(urljoin(base, g['url']))}</guid><pubDate>{format_datetime(parse_time(g['date']))}</pubDate><description>{html.escape(g['excerpt'])}</description></item>\n" for g in pub.growth[:50])
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>{html.escape(cfg["name"])} 성장 기록</title><link>{html.escape(base)}</link><description>{html.escape(cfg["description"])}</description><language>ko</language><atom:link href="{html.escape(urljoin(base, "feed.xml"))}" rel="self" type="application/rss+xml"/>\n{items}</channel></rss>\n'


# ---------- 검사 ----------
def check_links(out: Path) -> list[str]:
    """모든 HTML의 내부 링크와 자산, 페이지 안 앵커를 확인한다."""
    bad, ids = [], {}
    pages = {p: p.read_text(encoding="utf-8") for p in out.rglob("*.html")}
    for p, t in pages.items():
        ids[p.resolve()] = set(re.findall(r'\sid="([^"]+)"', t))
    manifest = json.loads((out / "data" / "data_manifest.json").read_text(encoding="utf-8"))
    base_path = urlparse(manifest["site_url"]).path
    for p, t in pages.items():
        for link in re.findall(r'(?:href|src)="([^"]+)"', t):
            link = html.unescape(link)
            if re.match(r"(https?:|mailto:|data:)", link):
                continue
            path, _, anchor = link.partition("#")
            path = path.split("?")[0]
            target = (out / path[len(base_path):] if path.startswith(base_path) and base_path != "/" else out / path.lstrip("/") if path.startswith("/") else p.parent / path) if path else p
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                bad.append(f"{p.relative_to(out)} → {link}")
            elif anchor and target.suffix == ".html" and anchor not in ids[target.resolve()]:
                bad.append(f"{p.relative_to(out)} → {link} (위치 없음)")
    return sorted(set(bad))
