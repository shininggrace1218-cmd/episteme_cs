"""A4 인쇄용 HTML과 PDF. 외부 AI나 네트워크를 쓰지 않는다. PDF는 PC에 이미 있는 Edge/Chrome으로 만든다."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

from .mastery import LEVELS, STATES
from .notes import HEADING
from .render import render
from .state import DOMAINS, EVENT_TYPES, State, domain_name
from .util import REPO_ROOT, EpistemeError, day, end_of_day, filename, now_iso, parse_time

WHAT = {"textbook": "교과서", "growth": "성장 기록", "log": "학습 노트", "cv": "소개와 역량", "map": "지식 지도 요약"}
BOOK = ("definition", "why", "mechanism", "example", "limits", "first_question", "gaps", "misconceptions", "confirmed", "checks", "next_questions", "sources")


def find_browser() -> str | None:
    env = os.environ
    names = [env.get("CHROME_PATH")]
    if sys.platform == "win32":
        for base in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles"), env.get("LOCALAPPDATA")):
            if base:
                names += [rf"{base}\Microsoft\Edge\Application\msedge.exe", rf"{base}\Google\Chrome\Application\chrome.exe"]
    elif sys.platform == "darwin":
        names += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    names += [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome")]
    return next((n for n in names if n and Path(n).is_file()), None)


def to_pdf(html_path: Path, pdf_path: Path):
    exe = find_browser()
    if not exe:
        raise EpistemeError("PDF를 만들 브라우저(Edge 또는 Chrome)를 찾지 못했습니다.", f"만들어 둔 HTML을 브라우저로 열고 Ctrl+P → 'PDF로 저장'을 고르세요: {html_path}")
    with tempfile.TemporaryDirectory() as tmp:
        args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--user-data-dir={tmp}", f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.insert(1, "--no-sandbox")
        try:
            r = subprocess.run(args, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            raise EpistemeError("PDF 만들기가 끝나지 않았습니다.", f"HTML을 직접 열어 인쇄하세요: {html_path}") from None
    if not pdf_path.is_file() or pdf_path.read_bytes()[:4] != b"%PDF":
        raise EpistemeError("PDF를 만들지 못했습니다.", f"HTML을 직접 열어 인쇄하세요: {html_path}", [{"message": r.stderr.decode(errors="replace")[-300:]}])


class PrivateSource:
    def __init__(self, ws):
        self.s = State(ws)
        from .vault import guard
        guard(self.s)
        self.stamp = f"{now_iso(ws.tz)[:10]} 생성, 비공개 전체 자료, 버전 {self.s.revision()}"

    def concepts(self, domain):
        d = self.s.depths()
        ids = [c for c, n in self.s.notes.items() if not domain or n.meta.get("domain") == domain]
        out = []
        for c in sorted(ids, key=lambda c: (list(DOMAINS).index(self.s.notes[c].meta["domain"]) if self.s.notes[c].meta["domain"] in DOMAINS else 99, d[c], self.s.title(c))):
            n, a = self.s.notes[c], self.s.summary(c)
            out.append({"id": c, "title": self.s.title(c), "en": n.meta.get("title_en"), "domain": n.meta["domain"], "desc": n.meta.get("description") or "", "state": a["state"], "level": a["level"], "score": a["score"], "coverage": a["coverage"], "last": a["last_verified"],
                        "sections": n.sections(), "pre": [self.s.title(p) for p in self.s.prerequisites(c)]})
        return out

    def growth(self):
        return [{"title": n.meta["title"], "date": day(n.meta["date"]), "body": n.body, "status": n.meta.get("review_status")} for n in self.s.growth.values()]

    def events(self):
        return [{"at": e["occurred_at"], "type": e["event_type"], "text": e["observed_behavior"], "concepts": [self.s.title(c) for c in e["concept_ids"]]} for e in self.s.events]

    def profile(self):
        return self.s.profile(), list(self.s.competencies.values()), list(self.s.projects.values())


class PublicSource:
    """공개 자료만 읽는다. 비공개 작업공간을 열지 않는다."""

    def __init__(self, repo):
        from .sitegen import Public
        self.p = Public(repo)
        self.stamp = f"{day(self.p.manifest['generated_at'])} 생성, 공개 승인 자료, 버전 {self.p.manifest['revision']}"

    def concepts(self, domain):
        return [{"id": c, "title": x["title"], "en": x["title_en"], "domain": x["domain"], "desc": x["description"], "state": x["state"], "level": x["assessment"]["level"], "score": x["assessment"]["score"], "coverage": x["assessment"]["coverage"], "last": x["assessment"]["last_verified"],
                 "sections": x["raw"], "pre": [self.p.concepts[p]["title"] for p in self.p.pre[c]]} for d, ids in self.p.domains().items() if not domain or d == domain for c in ids for x in [self.p.concepts[c]]]

    def growth(self):
        return [{"title": g["title"], "date": day(g["date"]), "body": g["body"], "status": "user_reviewed"} for g in self.p.growth]

    def events(self):
        return [{"at": e["occurred_at"], "type": e["event_type"], "text": e["summary"] or "공개용 요약 없음", "concepts": [self.p.concepts[c]["title"] for c in e["concept_ids"]]} for e in self.p.events]

    def profile(self):
        return self.p.profile["profile"], self.p.competencies, self.p.projects


def run(ws, what, scope="private", domain=None, start=None, end=None, answers=True, pdf=True, out_dir=None, repo=None) -> dict:
    if what not in WHAT:
        raise EpistemeError("출력 종류를 확인하세요.")
    if domain and domain not in DOMAINS:
        raise EpistemeError(f"알 수 없는 분야입니다: {domain}", "가능한 값: " + ", ".join(DOMAINS))
    if what == "textbook" and not domain:
        raise EpistemeError("교과서로 만들 분야를 고르세요.", "예: --domain data-systems")
    src = PublicSource(Path(repo) if repo else REPO_ROOT) if scope == "public" else PrivateSource(ws)
    md = lambda t: Markup(render(t, None, open_answers=answers, shift=2))
    lo, hi = parse_time(start) if start else None, end_of_day(end) if end else None
    within = lambda t: (lo is None or parse_time(t) >= lo) and (hi is None or parse_time(t) <= hi)
    span = f"{start or '처음'}부터 {end or '지금'}까지"
    parts, toc, title, lead = [], False, WHAT[what], ""
    if what == "textbook":
        items = src.concepts(domain)
        if not items:
            raise EpistemeError("이 분야에는 아직 개념이 없습니다.")
        title, toc, lead = f"{domain_name(domain)}", True, f"개념 {len(items)}개를 선수 지식 순서로 엮은 개인 교과서"
        for c in items:
            sec = [(HEADING[k], md(c["sections"][k])) for k in BOOK if c["sections"].get(k)]
            if not c["sections"].get("definition"):
                sec.insert(0, (None, Markup("<p class='empty'>아직 작성하지 않은 내용입니다. ChatGPT에 초안을 요청할 수 있습니다.</p>")))
            parts.append({"title": c["title"], "en": c["en"] if c["en"] != c["title"] else "", "sub": STATES[c["state"]] + (f". 먼저 볼 것: {', '.join(c['pre'])}" if c["pre"] else ""), "sections": sec})
    elif what == "growth":
        rows = sorted((g for g in src.growth() if within(g["date"])), key=lambda g: g["date"])
        title, toc, lead = "성장 연감", len(rows) > 1, f"{span}의 기록 {len(rows)}편"
        parts = [{"title": g["title"], "en": "", "sub": g["date"] + ("" if g["status"] == "user_reviewed" else ", 아직 검토하지 않은 AI 초안"), "sections": [(None, md(g["body"]))]} for g in rows]
    elif what == "log":
        rows = sorted((e for e in src.events() if within(e["at"])), key=lambda e: parse_time(e["at"]))
        title, lead = "학습 노트", f"{span}의 학습 사건 {len(rows)}개"
        for d in dict.fromkeys(day(e["at"]) for e in rows):
            li = "".join(f"<li><strong>{EVENT_TYPES[e['type']]}</strong> {escape(', '.join(e['concepts']))}<br>{escape(e['text'])}</li>" for e in rows if day(e["at"]) == d)
            parts.append({"title": d, "en": "", "sub": "", "sections": [(None, Markup(f"<ul>{li}</ul>"))]})
    elif what == "map":
        title, lead = "지식 지도 요약", "분야별 개념과 현재 확인된 단계"
        cs = src.concepts(domain)
        for d in dict.fromkeys(c["domain"] for c in cs):
            tr = "".join(f"<tr><td>{escape(c['title'])}</td><td>{c['level']} {LEVELS[c['level']]}</td><td>{'미확인' if c['score'] is None else round(c['score'])}</td><td>{round((c['coverage'] or 0) * 100)}%</td><td>{escape(', '.join(c['pre']))}</td></tr>" for c in cs if c["domain"] == d)
            parts.append({"title": domain_name(d), "en": "", "sub": "", "sections": [(None, Markup(f"<table><thead><tr><th>개념</th><th>단계</th><th>이해도</th><th>확인 범위</th><th>선수 지식</th></tr></thead><tbody>{tr}</tbody></table>"))]})
    else:
        from .sitegen import ASSIST, BASIS, PROFILE
        prof, comps, projs = src.profile()
        title, lead = "소개와 역량", (prof.get("intro") or {}).get("value", "")
        ul = lambda xs: Markup("<ul>" + "".join(f"<li>{x}</li>" for x in xs) + "</ul>")
        for f in ("background", "interests", "goals"):
            if prof.get(f):
                parts.append({"title": PROFILE[f], "en": "", "sub": "", "sections": [(None, ul(escape(i["value"]) for i in prof[f]))]})
        if comps:
            parts.append({"title": "역량", "en": "", "sub": "AI 평가, 본인 보고, 외부 인증을 구분해 적었습니다.", "sections": [(None, ul(f"<strong>{escape(k['name'])}</strong> ({BASIS[k['basis']]}, {ASSIST[k['independence']]})<br>{escape(k.get('description') or '')}" for k in comps))]})
        if projs:
            parts.append({"title": "프로젝트", "en": "", "sub": "", "sections": [(p["name"], md("\n\n".join(f"**{l}:** {p[k]}" for k, l in (("problem", "문제"), ("performed", "직접 한 일"), ("ai_contribution", "AI가 한 일"), ("result", "결과"), ("limits", "한계")) if p.get(k)))) for p in projs]})
        top = sorted((c for c in src.concepts(None) if c["level"] not in ("U", "L0")), key=lambda c: c["level"], reverse=True)[:12]
        if top:
            parts.append({"title": "확인된 개념", "en": "", "sub": "단계는 AI가 근거로 추정했습니다.", "sections": [(None, ul(f"{escape(c['title'])}: {LEVELS[c['level']]} ({day(c['last'])})" for c in top))]})
    if not parts:
        parts = [{"title": "기록 없음", "en": "", "sub": "", "sections": [(None, Markup("<p>고른 범위에 해당하는 기록이 없습니다.</p>"))]}]
    out = Path(out_dir) if out_dir else (ws.root / "exports" if ws else REPO_ROOT / "dist-export")
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "assets" / "site.css").exists():
        shutil.copytree(REPO_ROOT / "site" / "static", out / "assets", dirs_exist_ok=True, ignore=shutil.ignore_patterns("js", "vendor"))
    env = Environment(loader=FileSystemLoader(REPO_ROOT / "site" / "templates"), autoescape=True)
    html = env.get_template("print.html").render(title=title, lead=lead, meta=src.stamp + ". 이해도는 AI 추정이며 공인 자격이 아닙니다.", parts=parts, toc=toc)
    name = filename(f"EPISTEME {title} {'공개' if scope == 'public' else '비공개'} {start or ''}{'~' + end if end else ''}").strip()
    page = out / f"{name}.html"
    page.write_text(html, encoding="utf-8")
    files, note = [str(page)], ""
    if pdf:
        try:
            to_pdf(page, out / f"{name}.pdf")
            files.append(str(out / f"{name}.pdf"))
        except EpistemeError as e:
            note = f"{e.message} {e.hint}"
    return {"files": files, "note": note}
