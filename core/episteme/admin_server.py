"""로컬 관리 화면 서버. 127.0.0.1에만 열리며 표준 라이브러리만 쓴다.

방어: Host·Origin 확인(DNS rebinding, 외부 사이트의 요청 차단), 실행마다 바뀌는 토큰, 엄격한 CSP, 경로 검사, 본문 크기 제한.
"""
from __future__ import annotations

import json
import mimetypes
import secrets
import shutil
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__, actions, backup, context, export, package, publish, review, sitegen, vault
from .mastery import LEVELS, STATES
from .notes import HEADING, PERSONAL, PRIVATE, Note
from .render import render
from .state import DOMAINS, EVENT_TYPES, State, domain_name
from .util import REPO_ROOT, EpistemeError, canonical, day, sha
from .validate import check
from .workspace import Workspace, inside

MAX_BODY = 6_000_000
UI = REPO_ROOT / "admin"
STATIC = REPO_ROOT / "site" / "static"
CSP = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
PREVIEW_CSP = "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"


class Api:
    def __init__(self, ws: Workspace):
        self.ws = ws

    # ---- 읽기 ----
    def get_status(self, q):
        s = State(self.ws)
        applied = [p for p in s.packages if p["status"] == "applied"]
        inbox = [r for r in self.ws.list("inbox", ".json") if "quarantine" not in r]
        q_all = review.queue(s)
        log = [json.loads(x) for x in (self.ws.read_text("logs/operations.jsonl") or "").splitlines()[-30:]]
        cand = [c for c in publish.candidates(s, include_unchanged=False)] if not s.problems else []
        conflicts = json.loads(self.ws.read_text(".episteme/auto_conflicts.json") or "[]")
        try:
            git = publish.git_status(self.ws)
        except EpistemeError as e:
            git = {"is_repo": False, "error": e.message}
        nxt = ("고쳐야 할 노트가 있습니다. 아래 안내대로 먼저 고치세요." if s.problems else "inbox에 있는 패키지를 확인하고 반영하세요." if inbox else "자동 구역에 직접 쓴 글이 있습니다. 어떻게 할지 고르세요." if conflicts
               else "ChatGPT에서 공부한 뒤 '오늘 학습 반영해 줘'라고 말하고, 받은 JSON을 '학습 반영'에 넣으세요." if not applied else "복습할 개념이 있습니다. ChatGPT에서 '복습'이라고 말해 보세요." if any(x["is_due"] for x in q_all) else "학습을 이어 가세요. 최신 컨텍스트를 만들어 ChatGPT에 전달하면 더 잘 맞는 설명을 받을 수 있습니다.")
        return {"version": __version__, "workspace": str(self.ws.root), "vault": str(self.ws.root / "vault"), "concepts": len(s.notes), "assessed": sum(bool(s.summary(c)["points"]) for c in s.notes), "events": len(s.events), "revision": s.revision() if not s.problems else None,
                "last_import": applied[-1]["recorded_at"] if applied else None, "last_publish": next((x["at"] for x in reversed(log) if x["kind"] == "publish"), None), "inbox": inbox, "quarantine": [r for r in self.ws.list("inbox/quarantine", ".txt")],
                "review": [{**x, "tasks": len(x["tasks"])} for x in q_all[:8]], "due": sum(x["is_due"] for x in q_all), "next_learning": review.next_learning(s, 5), "problems": s.problems, "auto_conflicts": conflicts, "pending_publish": len([c for c in cand if c["status"] == "changed"]), "candidates": len(cand),
                "next_action": nxt, "git": git, "log": log[::-1][:10], "questions": [x for x in s.questions.values() if x["status"] in ("new", "in_progress")], "sensitive_terms": len(self.ws.config.get("sensitive_terms", [])), "goals": self.ws.config.get("goals", [])}

    def get_validate(self, q):
        return {"rows": check(self.ws)}

    def get_concepts(self, q):
        s = State(self.ws)
        ok = publish.approved(s)
        return {"concepts": [{"id": c, "title": s.title(c), "title_en": n.meta.get("title_en") or "", "aliases": n.meta.get("aliases") or [], "domain": n.meta.get("domain"), "domain_name": domain_name(n.meta.get("domain")), "file": n.rel, **{k: v for k, v in s.summary(c).items() if k in ("level", "state", "score", "coverage", "confidence", "last_verified")},
                              "edited": vault.edited_sections(s, c) if n.meta.get("origin") != "user" else [], "public": ("concept", c) in ok} for c, n in sorted(s.notes.items(), key=lambda x: (str(x[1].meta.get("domain")), s.title(x[0])))],
                "growth": [{"id": g, "title": n.meta["title"], "date": day(n.meta["date"]), "file": n.rel, "review_status": n.meta.get("review_status"), "public": ("growth", g) in ok} for g, n in sorted(s.growth.items(), key=lambda x: str(x[1].meta["date"]), reverse=True)],
                "broken": s.problems, "levels": LEVELS, "states": STATES}

    def get_note(self, q):
        d = actions.read_note(self.ws, q["file"])
        try:
            n = Note.parse(d["file"], d["text"])
            nid = n.meta.get("id")
            d.update(id=nid, title=n.meta.get("title"), html=self._html(n.body), versions=actions.versions(self.ws, nid) if nid else [], original=self.ws.read_text(f"archive/ai_originals/{nid}.md") if nid and str(nid).startswith("g-") else None, review_status=n.meta.get("review_status"), error=None)
        except EpistemeError as e:
            d.update(id=None, html="", versions=[], original=None, error={"message": e.message, "hint": e.hint})
        return d

    def _html(self, body):
        s = State(self.ws)
        return render(body, lambda name: "#/editor?file=" + s.notes[s.resolve(name)].rel if s.resolve(name) else None)

    def get_assessments(self, q):
        s = State(self.ws)
        out = []
        dead = {a["target_id"]: a for a in s.assessments if a.get("record") == "status" and a["action"] in ("supersede", "reject")}
        dead |= {a["supersedes"]: {"action": "supersede", "reason": "새 평가로 대체됨"} for a in s.assessments if a.get("supersedes")}
        points = {p["assessment_id"]: p for c in s.notes for p in s.summary(c)["points"]}
        for a in s.assessments:
            if a.get("record") == "status":
                continue
            p = points.get(a["assessment_id"])
            out.append({"id": a["assessment_id"], "concept_id": a["concept_id"], "title": s.title(a["concept_id"]), "at": a["assessed_at"], "recorded_at": a["recorded_at"], "type": a["assessor"]["type"], "model": a["assessor"].get("model"), "explanation": a.get("change_explanation"), "uncertainty": a.get("uncertainty"),
                        "point": {k: p[k] for k in ("score", "provisional", "coverage", "confidence", "level", "delta", "comparable_with_previous", "capped", "human_reviewed")} if p else None, "removed": dead.get(a["assessment_id"]),
                        "dimensions": {k: {**d, "evidence": [{f: s.evidence[i].get(f) for f in ("content", "kind", "ai_assistance", "polarity", "occurred_at", "content_type")} for i in d["evidence_ids"] if i in s.evidence]} for k, d in a["dimensions"].items()}})
        out.sort(key=lambda x: (x["at"], x["recorded_at"]), reverse=True)
        return {"assessments": out, "rubric": s.rubric, "concepts": [{"id": c, "title": s.title(c)} for c in sorted(s.notes, key=s.title)],
                "tasks": [{**t, "title": s.title(t["concept_id"])} for t in s.review_tasks.values() if t.get("status") == "open"], "checks": {c: s.notes[c].section("checks") and render(s.notes[c].section("checks")) for c in {a["concept_id"] for a in out} if c in s.notes}}

    def get_questions(self, q):
        s = State(self.ws)
        return {"questions": [{**x, "concepts": [s.title(c) for c in x["concept_ids"]]} for x in s.questions.values()]}

    def get_candidates(self, q):
        s = State(self.ws)
        vault.guard(s)
        return {"items": publish.candidates(s), "kinds": publish.KINDS, "notice": publish.NOTICE, "headings": {k: v for k, v in HEADING.items() if k not in PRIVATE}, "personal": sorted(PERSONAL), "profile_fields": {k: v for k, v in vault.PROFILE_LABEL.items() if k in s.profile()}}

    def get_plan(self, q):
        p = publish.plan_publish(self.ws)
        p.pop("files")
        return {**p, "git": publish.git_status(self.ws)}

    def get_backups(self, q):
        return {"backups": backup.listing(self.ws)}

    def get_exports(self, q):
        base = self.ws.root / "exports"
        return {"files": sorted((p.name for p in base.glob("EPISTEME*") if p.is_file()), key=lambda n: -(base / n).stat().st_mtime), "domains": {k: v["ko"] for k, v in DOMAINS.items()}, "browser": bool(export.find_browser())}

    def get_inbox(self, q):
        rel = q["file"]
        if not rel.startswith("inbox/"):
            raise EpistemeError("inbox 안의 파일만 열 수 있습니다.")
        return {"text": self.ws.read_text(rel)}

    # ---- 쓰기 ----
    def post_import_preview(self, b):
        return package.preview(self.ws, b["text"], b.get("choices"), b.get("exclude") or ())

    def post_import_apply(self, b):
        return package.apply(self.ws, b["text"], b["token"], b.get("choices"), b.get("exclude") or ())

    def post_import_reject(self, b):
        package.reject(self.ws, b["text"], b.get("reason", ""))
        return {"status": "rejected"}

    def post_note_save(self, b):
        return actions.save_note(self.ws, b["file"], b["text"], b["hash"], bool(b.get("force")))

    def post_note_preview(self, b):
        n = Note.parse(b["file"], b["text"])
        return {"html": self._html(n.body)}

    def post_note_rename(self, b):
        with self.ws.transaction("rename") as tx:
            rel = vault.rename_concept(tx, b["id"], b["title"])
            vault.rebuild(tx)
        return {"file": rel}

    def post_assessment(self, b):
        return actions.assessment_action(self.ws, b["id"], b["action"], b.get("reason", ""))

    def post_self_report(self, b):
        return actions.self_report(self.ws, b["concept_id"], b["scores"], b.get("comment", ""))

    def post_reassess(self, b):
        return actions.request_reassessment(self.ws, b["concept_id"], b.get("note", ""))

    def post_question(self, b):
        return actions.set_question(self.ws, b["id"], b["status"])

    def post_rebuild(self, b):
        with self.ws.transaction("rebuild") as tx:
            return vault.rebuild(tx)

    def post_auto_conflict(self, b):
        with self.ws.transaction("auto conflict") as tx:
            vault.resolve_auto_conflict(tx, b["file"], b["block"], b["choice"])
            return vault.rebuild(tx)

    def post_context(self, b):
        return context.build(self.ws, b.get("query", ""), b.get("domain") or None, min(200_000, max(4000, int(b.get("max_chars") or 24000))))

    def post_snapshot(self, b):
        s = State(self.ws)
        snap = publish.snapshot(s, b["kind"], b["item_id"], b.get("include"), b.get("overrides"))
        from .scan import scan_text
        return {"snapshot": snap, "content_hash": sha(snap), "findings": scan_text(publish._plain(snap), "", self.ws.config.get("sensitive_terms", [])), "sections": [k for k, v in s.notes[b["item_id"]].sections().items() if v and k in HEADING and k not in PRIVATE] if b["kind"] == "concept" else []}

    def post_approve(self, b):
        return {"approved": len(publish.approve(self.ws, b["items"], b.get("acknowledged") is True))}

    def post_revoke(self, b):
        return {"revoked": publish.revoke(self.ws, b["items"])}

    def post_publish(self, b):
        return publish.apply_publish(self.ws, b["token"], b.get("confirmed") is True)

    def post_site_preview(self, b):
        """아직 저장소에 쓰지 않은 공개본으로 실제 사이트를 만들어 본다."""
        plan = publish.plan_publish(self.ws)
        base = self.ws.root / ".episteme" / "preview"
        shutil.rmtree(base, ignore_errors=True)
        for rel, text in plan["files"].items():
            p = base / "src" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
        r = sitegen.build(base / "src", base / "site", b["origin"] + "/preview/")
        return {**r, "broken_links": sitegen.check_links(base / "site"), "url": "/preview/"}

    def post_commit(self, b):
        return publish.git_commit(self.ws, b.get("message", ""), b.get("confirmed") is True)

    def post_push(self, b):
        return publish.git_push(self.ws, b.get("confirmed") is True)

    def post_export(self, b):
        r = export.run(self.ws, b["what"], b.get("scope", "private"), b.get("domain") or None, b.get("start") or None, b.get("end") or None, bool(b.get("answers", True)), bool(b.get("pdf", True)), repo=publish.repo_path(self.ws) if b.get("scope") == "public" else None)
        return {"files": [Path(f).name for f in r["files"]], "note": r["note"]}

    def post_report(self, b):
        return actions.growth_report(self.ws, b["kind"], b["period"])

    def post_backup(self, b):
        return {"name": backup.create(self.ws)}

    def post_restore_preview(self, b):
        return backup.diff(self.ws, b["name"])

    def post_restore(self, b):
        if b.get("confirmed") is not True:
            raise EpistemeError("복원을 확인해 주세요.")
        return backup.restore(self.ws, b["name"])

    def post_settings(self, b):
        clean = lambda xs: sorted({str(x).strip()[:100] for x in xs if str(x).strip()})
        if "add_terms" in b:
            self.ws.save_config(sensitive_terms=clean([*self.ws.config.get("sensitive_terms", []), *b["add_terms"]]))
        if "goals" in b:
            self.ws.save_config(goals=clean(b["goals"]))
        return {"terms": len(self.ws.config.get("sensitive_terms", [])), "goals": self.ws.config.get("goals", [])}


def make_handler(api: Api, port_ref: list, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version, protocol_version = "EPISTEME", "", "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _origins(self):
            return {f"http://127.0.0.1:{port_ref[0]}", f"http://localhost:{port_ref[0]}"}

        def _send(self, code, body: bytes, ctype="application/json; charset=utf-8", csp=CSP, extra=()):
            self.send_response(code)
            for k, v in [("Content-Type", ctype), ("Content-Length", str(len(body))), ("Content-Security-Policy", csp), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"), ("Cache-Control", "no-store"), *extra]:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, canonical(obj).encode("utf-8"))

        def _fail(self, code, message, hint="", details=()):
            self._json(code, {"error": message, "hint": hint, "details": list(details)})

        def _guard(self, api_call: bool) -> bool:
            if "http://" + (self.headers.get("Host") or "") not in self._origins():
                self.close_connection = True
                self._fail(403, "허용되지 않은 주소로 접속했습니다.")
                return False
            origin = self.headers.get("Origin")
            if (origin and origin not in self._origins()) or (api_call and self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")):
                self.close_connection = True
                self._fail(403, "다른 사이트에서 온 요청이라 차단했습니다.")
                return False
            if api_call and not secrets.compare_digest(self.headers.get("X-Episteme-Token") or "", token):
                self.close_connection = True
                self._fail(403, "관리 화면이 다시 시작되었습니다.", "페이지를 새로 고치세요.")
                return False
            return True

        def _call(self, fn, arg):
            try:
                self._json(200, fn(arg))
            except EpistemeError as e:
                self._fail(400, e.message, e.hint, e.details)
            except (KeyError, TypeError, ValueError) as e:
                traceback.print_exc()
                self._fail(400, "요청 형식이 올바르지 않습니다.", type(e).__name__)
            except OSError as e:
                self._fail(500, "파일을 읽거나 쓰지 못했습니다.", f"{e.strerror or e}. 다른 프로그램이 파일을 열고 있는지 확인하세요. 중단된 변경은 자동으로 되돌립니다.")
            except Exception:
                traceback.print_exc()
                self._fail(500, "예상하지 못한 오류가 났습니다.", "관리 화면을 실행한 창의 오류 내용을 확인하세요. 기록은 바뀌지 않았습니다.")

        def do_GET(self):
            u = urlparse(self.path)
            path = unquote(u.path)
            if path.startswith("/api/"):
                if self._guard(True):
                    fn = getattr(api, "get_" + path[5:].replace("-", "_"), None) if path[5:].replace("-", "").replace("_", "").isalnum() else None
                    self._call(fn, {k: v[0] for k, v in parse_qs(u.query).items()}) if fn else self._fail(404, "없는 기능입니다.")
                return
            if not self._guard(False):
                return
            if path in ("/", "/index.html"):
                page = (UI / "index.html").read_text(encoding="utf-8").replace("{{TOKEN}}", token)
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            for prefix, base, csp in (("/ui/", UI, CSP), ("/assets/", STATIC, CSP), ("/preview/", api.ws.root / ".episteme" / "preview" / "site", PREVIEW_CSP), ("/exports/", api.ws.root / "exports", PREVIEW_CSP)):
                if path.startswith(prefix):
                    f = base / path[len(prefix):]
                    if ".." in path.split("/") or "\\" in path or not inside(f, base):
                        return self._fail(403, "허용되지 않은 경로입니다.")
                    if f.is_dir():
                        f = f / "index.html"
                    if not f.is_file():
                        return self._fail(404, "파일이 없습니다.")
                    ctype = {".js": "text/javascript", ".css": "text/css", ".md": "text/plain", ".jsonl": "text/plain", ".html": "text/html"}.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                    return self._send(200, f.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""), csp)
            self._fail(404, "페이지가 없습니다.")

        def do_POST(self):
            u = urlparse(self.path)
            if not self._guard(True):
                return
            if self.headers.get("Origin") not in self._origins():
                self.close_connection = True
                return self._fail(403, "출처를 확인할 수 없는 요청입니다.")
            if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
                self.close_connection = True
                return self._fail(415, "JSON 요청만 받습니다.")
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= MAX_BODY:
                self.close_connection = True
                return self._fail(413, "내용이 너무 큽니다.")
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
                assert isinstance(body, dict)
            except (ValueError, AssertionError):
                return self._fail(400, "요청 형식이 올바르지 않습니다.")
            name = u.path[5:].replace("-", "_") if u.path.startswith("/api/") else ""
            fn = getattr(api, "post_" + name, None) if name.replace("_", "").isalnum() else None
            if not fn:
                return self._fail(404, "없는 기능입니다.")
            if name == "site_preview":
                body["origin"] = self.headers["Origin"]
            self._call(fn, body)

    return Handler


def serve(ws: Workspace, port: int = 8765):
    token, ref = secrets.token_urlsafe(24), [port]
    for p in ([port] if port == 0 else range(port, port + 10)):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), make_handler(Api(ws), ref, token))
            break
        except OSError:
            continue
    else:
        raise EpistemeError("사용할 수 있는 포트가 없습니다.", "--port 로 다른 번호를 지정하세요.")
    srv.daemon_threads = True
    ref[0] = srv.server_address[1]
    return srv, token


def run(ws: Workspace, port: int = 8765, open_browser: bool = True):
    srv, _ = serve(ws, port)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"관리 화면: {url}\n이 창을 닫거나 Ctrl+C를 누르면 끝납니다.", flush=True)
    if open_browser:
        threading.Timer(0.6, webbrowser.open, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("관리 화면을 끝냈습니다.")
    finally:
        srv.server_close()
    return 0
