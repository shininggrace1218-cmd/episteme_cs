"""명령줄 도구. 관리 화면과 같은 Core를 쓴다."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .util import REPO_ROOT, EpistemeError
from .workspace import Workspace


def say(*a):
    print(*a)


def ask(question: str) -> bool:
    try:
        return input(question + " [y/N] ").strip().lower() in ("y", "yes", "예", "네")
    except EOFError:
        return False


def print_plan(p):
    say(f"패키지: {p['package_id']} · 상태: {p['status']}")
    for e in p["errors"]:
        say(f"  [오류] {e['path']}: {e['message']}")
    for w in p["warnings"]:
        say(f"  [주의] {w['path']}: {w['message']}")
    for c in p["changes"]:
        line = f"  - {c['summary']}" + (" (제외)" if c.get("excluded") else "")
        if c["kind"] == "assessment":
            f = lambda s: "미확인" if not s or s["level"] == "U" else f"{s['level']} {round(s['score']) if s['score'] is not None else '종합 없음'} (확인 범위 {round(s['coverage'] * 100)}%)"
            line += f": {f(c.get('before'))} → {f(c.get('after'))}"
        say(line)
    for d in p["decisions"]:
        say(f"  [선택] {d['id']}: {d['question']} → {d['value']} (가능: {', '.join(o['value'] for o in d['options'])})")
    if p["repair_prompt"]:
        say("\nChatGPT에 붙여넣을 수정 요청:\n" + p["repair_prompt"])


def cmd_init(a):
    path = Path(a.path).expanduser() if a.path else None
    if not path:
        say(f"비공개 작업공간을 둘 새 폴더의 전체 경로를 입력하세요.\n예: {REPO_ROOT.parent / 'EPISTEME_PRIVATE'}")
        try:
            path = Path(input("> ").strip().strip('"')).expanduser()
        except EOFError:
            raise EpistemeError("경로가 필요합니다.", "--path <폴더>를 붙여 실행하세요.") from None
        if str(path) in ("", "."):
            raise EpistemeError("경로를 입력하지 않았습니다.")
    if not path.is_absolute():
        raise EpistemeError("전체 경로를 입력하세요.", f"예: {REPO_ROOT.parent / 'EPISTEME_PRIVATE'}")
    from . import vault
    ws = Workspace.create(path, a.timezone, a.public_repo)
    with ws.transaction("init") as tx:
        n = 0 if a.empty else vault.install_seed(tx)
        vault.rebuild(tx)
    if not a.no_remember:
        ws.remember()
    say(f"비공개 작업공간을 만들었습니다: {ws.root}\n기본 개념 노트 {n}개를 넣었습니다(모두 미확인 상태).\nObsidian에서 열 폴더: {ws.root / 'vault'}")
    if any(k in str(ws.root).lower() for k in ("onedrive", "dropbox", "google drive", "googledrive", "icloud")):
        say("주의: 클라우드 동기화 폴더 안입니다. 비공개 기록이 그 서비스의 서버로 전달됩니다. 원하지 않으면 이 폴더를 지우고 다른 위치에 다시 만드세요.")


def cmd_validate(a):
    from .publish import verify_public
    if a.public:
        rows = verify_public(Path(a.repo) if a.repo else REPO_ROOT)
        for r in rows:
            say(f"[차단] {r['where']}: {r['rule']} {r['excerpt']}")
        say("공개 자료 검사: " + ("통과" if not rows else f"문제 {len(rows)}개"))
        return 1 if rows else 0
    from .validate import check
    rows = check(Workspace.locate(a.workspace))
    for r in rows:
        say(f"[{'오류' if r['severity'] == 'error' else '주의'}] {r['message']}" + (f"\n        → {r['hint']}" if r["hint"] else ""))
    bad = sum(r["severity"] == "error" for r in rows)
    say(f"작업공간 검사: 오류 {bad}개, 주의 {len(rows) - bad}개")
    return 1 if bad else 0


def cmd_context(a):
    from . import context
    ws = Workspace.locate(a.workspace)
    r = context.build(ws, a.query or "", a.domain, a.max_chars)
    say(r["text"] if a.stdout else f"만들었습니다: {ws.root / 'context' / 'EPISTEME_CONTEXT.md'} ({r['chars']}자, {r['revision']})\nChatGPT 프로젝트 파일로 올리거나 대화에 첨부하세요. 비공개 정보가 들어 있습니다.")


def cmd_import(a):
    from . import package
    ws = Workspace.locate(a.workspace)
    raw = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8-sig")
    choices = dict(c.split("=", 1) for c in a.choose or [])
    p = package.preview(ws, raw, choices, a.exclude or [])
    print_plan(p)
    if a.dry_run or p["status"] == "duplicate":
        say("\n미리보기입니다. 아무것도 바꾸지 않았습니다." if a.dry_run else "")
        return 1 if p["status"] == "invalid" else 0
    if p["status"] == "invalid":
        package.apply(ws, raw)  # 격리만 수행한다
        say("\n검증에 실패해 inbox/quarantine에 격리했습니다. 기존 기록은 바뀌지 않았습니다.")
        return 1
    if not a.yes and not ask("\n이대로 반영할까요?"):
        say("반영하지 않았습니다.")
        return 0
    r = package.apply(ws, raw, p["token"], choices, a.exclude or [])
    say("반영했습니다: " + ", ".join(f"{k} {v}" for k, v in r["counts"].items()))


def cmd_review(a):
    from . import review
    from .state import State
    q = review.queue(State(Workspace.locate(a.workspace)), limit=a.limit)
    if a.json:
        say(json.dumps(q, ensure_ascii=False, indent=2))
        return
    for r in q:
        say(f"{'*' if r['is_due'] else ' '} {r['title']} · {r['level']} · 우선순위 {r['priority']:.2f} · 망각 가능성 {r['forgetting_risk']:.0%} · {', '.join(r['reasons']) or '예정일 전'}")
    say("* 표시는 복습 예정일이 지난 개념입니다." if q else "아직 평가된 개념이 없습니다.")


def cmd_rebuild(a):
    from . import vault
    ws = Workspace.locate(a.workspace)
    with ws.transaction("rebuild") as tx:
        r = vault.rebuild(tx)
    for m in r["messages"] + [f"{c['file']}: {c['message']}" for c in r["auto_conflicts"]]:
        say("- " + m)
    say(f"개념 {r['concepts']}개의 파생 뷰를 다시 만들었습니다.")


def cmd_publish(a):
    from . import publish
    from .state import State
    ws = Workspace.locate(a.workspace)
    if a.list or a.approve or a.revoke:
        rows = publish.candidates(State(ws), include_unchanged=False)
        if a.list:
            for r in rows:
                say(f"{r['kind']}:{r['item_id']} [{r['status']}] {r['title']}" + (f" · {r['problem']}" if r["problem"] else "") + "".join(f" · {f['severity']} {f['rule']}" for f in r["findings"]))
            return
        pick = lambda xs: [dict(zip(("kind", "item_id"), x.split(":", 1))) for x in xs or []]
        say(publish.NOTICE)
        if not a.yes and not ask("선택한 항목의 공개 상태를 바꿀까요?"):
            return
        if a.approve:
            say(f"승인: {len(publish.approve(ws, pick(a.approve), True))}개")
        if a.revoke:
            say(f"공개 취소: {publish.revoke(ws, pick(a.revoke))}개")
    p = publish.plan_publish(ws)
    for c in p["changes"]:
        say(f"  {c['change']:9} {c['path']}")
    for f in p["findings"]:
        say(f"  [{'차단' if f['severity'] == 'block' else '주의'}] {f['where']}: {f['rule']} {f['excerpt']}")
    say(f"공개 자료 변경 {len(p['changes'])}개 · 차단 사유 {sum(f['severity'] == 'block' for f in p['findings'])}개")
    if a.dry_run:
        return 1 if p["blocked"] else 0
    if p["changes"] and not p["blocked"]:
        say("\n" + p["notice"])
        if not a.yes and not ask("공개 자료를 저장소 폴더에 쓸까요?"):
            return 0
    publish.apply_publish(ws, p["token"], True)
    say("공개 자료를 갱신했습니다. 아직 인터넷에 올라가지는 않았습니다.")
    if a.commit:
        say(json.dumps(publish.git_commit(ws, a.message or "공개 자료 갱신", True), ensure_ascii=False))
    if a.push and (a.yes_push or ask("GitHub에 올려 인터넷에 공개할까요?")):
        say(json.dumps(publish.git_push(ws, True), ensure_ascii=False))


def cmd_export(a):
    from . import export
    ws = None if a.scope == "public" else Workspace.locate(a.workspace)
    out = export.run(ws, a.what, scope=a.scope, domain=a.domain, start=a.start, end=a.end, answers=not a.no_answers, pdf=not a.html_only, out_dir=a.out)
    for p in out["files"]:
        say(f"만들었습니다: {p}")
    if out.get("note"):
        say(out["note"])


def cmd_backup(a):
    from . import backup
    ws = Workspace.locate(a.workspace)
    if a.list:
        for b in backup.listing(ws):
            say(f"{b['name']}  {b['at']}  {b['label']}  {b['size'] // 1024}KB")
        return
    say(f"백업했습니다: {ws.root / 'backups' / backup.create(ws)}")


def cmd_restore(a):
    from . import backup
    ws = Workspace.locate(a.workspace)
    rows = backup.listing(ws)
    name = a.name or (rows[0]["name"] if rows else None)
    if not name:
        raise EpistemeError("백업이 없습니다.")
    d = backup.diff(ws, name)
    say(f"백업 {name} ({d['created_at']})로 되돌리면:\n  되살아나는 파일 {len(d['added_back'])}개, 바뀌는 파일 {len(d['changed'])}개, 사라지는 파일 {len(d['removed'])}개")
    for k, t in (("removed", "사라짐"), ("changed", "바뀜"), ("added_back", "되살아남")):
        for r in d[k][:15]:
            say(f"    {t}: {r}")
    if a.dry_run or not (a.yes or ask("현재 상태를 먼저 백업한 뒤 복원할까요?")):
        say("복원하지 않았습니다.")
        return
    say(f"복원했습니다. 복원 직전 상태: {backup.restore(ws, name)['safety_backup']}")


def cmd_report(a):
    from . import actions
    r = actions.growth_report(Workspace.locate(a.workspace), a.kind, a.period)
    say(f"성장 보고서: {r['file']}")


def cmd_site(a):
    from . import sitegen
    out = Path(a.out).resolve() if a.out else REPO_ROOT / "dist"
    r = sitegen.build(REPO_ROOT, out, base_url=a.base_url)
    say(f"사이트를 만들었습니다: {out} (페이지 {r['pages']}개, {r['seconds']}초)")
    for p in sitegen.check_links(out):
        say(f"  [끊어진 링크] {p}")
        a.failed = True
    if a.serve:
        import functools
        import http.server
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
        say(f"http://127.0.0.1:{a.port}/ 에서 볼 수 있습니다. 끝내려면 Ctrl+C")
        with http.server.ThreadingHTTPServer(("127.0.0.1", a.port), h) as s:
            try:
                s.serve_forever()
            except KeyboardInterrupt:
                pass
    return 1 if getattr(a, "failed", False) else 0


def cmd_admin(a):
    from . import admin_server
    return admin_server.run(Workspace.locate(a.workspace), port=a.port, open_browser=not a.no_browser)


def cmd_mcp(a):
    from . import mcp_server
    mcp_server.run(Workspace.locate(a.workspace), allow_write=a.allow_write)


def cmd_config(a):
    ws = Workspace.locate(a.workspace)
    if a.add_term:
        ws.save_config(sensitive_terms=sorted({*ws.config.get("sensitive_terms", []), *a.add_term}))
    if a.goal:
        ws.save_config(goals=a.goal)
    if a.public_repo:
        ws.save_config(public_repo=str(Path(a.public_repo).resolve()))
    say(f"작업공간: {ws.root}\n공개 저장소: {ws.config['public_repo']}\n금지어 {len(ws.config.get('sensitive_terms', []))}개 등록됨\n목표: {', '.join(ws.config.get('goals', [])) or '없음'}")


def parser():
    p = argparse.ArgumentParser(prog="python -m episteme", description="EPISTEME 개인 지식·학습 기록 도구")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="명령")

    def cmd(name, fn, help_, ws=True):
        c = sub.add_parser(name, help=help_)
        c.set_defaults(fn=fn)
        if ws:
            c.add_argument("--workspace", help="비공개 작업공간 경로(기본: init에서 기억한 곳)")
        return c

    c = cmd("init", cmd_init, "비공개 작업공간 만들기", ws=False)
    c.add_argument("--path")
    c.add_argument("--public-repo")
    c.add_argument("--timezone", default="Asia/Seoul")
    c.add_argument("--empty", action="store_true", help="기본 개념 노트를 넣지 않음")
    c.add_argument("--no-remember", action="store_true", help="이 경로를 기본 작업공간으로 기억하지 않음")
    c = cmd("validate", cmd_validate, "데이터·스키마·링크·보안 검사")
    c.add_argument("--public", action="store_true", help="공개 저장소의 자료만 검사(CI용)")
    c.add_argument("--repo")
    c = cmd("context", cmd_context, "ChatGPT에 줄 학습 컨텍스트 만들기")
    c.add_argument("query", nargs="?")
    c.add_argument("--domain")
    c.add_argument("--max-chars", type=int, default=24000)
    c.add_argument("--stdout", action="store_true")
    c = cmd("import", cmd_import, "Learning Update Package 반영")
    c.add_argument("file", help="JSON 파일 경로, 또는 표준 입력은 -")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--yes", action="store_true", help="확인 질문 없이 반영(선택 항목은 안전한 기본값)")
    c.add_argument("--choose", action="append", metavar="ID=값")
    c.add_argument("--exclude", action="append", metavar="항목")
    c = cmd("review", cmd_review, "복습 대기열")
    c.add_argument("--limit", type=int, default=20)
    c.add_argument("--json", action="store_true")
    cmd("rebuild", cmd_rebuild, "Obsidian 편집 반영과 파생 뷰 재생성")
    c = cmd("publish", cmd_publish, "공개 승인과 공개 자료 생성")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--list", action="store_true", help="승인 대기 항목 보기")
    c.add_argument("--approve", action="append", metavar="종류:ID")
    c.add_argument("--revoke", action="append", metavar="종류:ID")
    c.add_argument("--yes", action="store_true")
    c.add_argument("--commit", action="store_true")
    c.add_argument("--push", action="store_true")
    c.add_argument("--yes-push", action="store_true", help="push 확인 질문도 생략")
    c.add_argument("--message")
    c = cmd("export", cmd_export, "교과서·일기·보고서·CV 출력")
    c.add_argument("what", choices=["textbook", "growth", "log", "cv", "map"])
    c.add_argument("--scope", choices=["private", "public"], default="private")
    c.add_argument("--domain")
    c.add_argument("--start")
    c.add_argument("--end")
    c.add_argument("--no-answers", action="store_true")
    c.add_argument("--html-only", action="store_true")
    c.add_argument("--out")
    c = cmd("report", cmd_report, "월간·분기·연간 성장 보고서 틀 만들기")
    c.add_argument("kind", choices=["month", "quarter", "year"])
    c.add_argument("period", help="2026-01, 2026-Q1, 2026")
    c = cmd("backup", cmd_backup, "비공개 백업 만들기")
    c.add_argument("--list", action="store_true")
    c = cmd("restore", cmd_restore, "백업에서 복원")
    c.add_argument("name", nargs="?")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--yes", action="store_true")
    c = cmd("site", cmd_site, "공개 웹사이트 빌드", ws=False)
    c.add_argument("--base-url")
    c.add_argument("--out")
    c.add_argument("--serve", action="store_true")
    c.add_argument("--port", type=int, default=4173)
    c = cmd("admin", cmd_admin, "로컬 관리 화면 실행")
    c.add_argument("--port", type=int, default=8765)
    c.add_argument("--no-browser", action="store_true")
    c = cmd("mcp", cmd_mcp, "로컬 MCP 서버(선택 기능)")
    c.add_argument("--allow-write", action="store_true", help="승인된 업데이트 반영 도구까지 허용")
    c = cmd("config", cmd_config, "작업공간 설정")
    c.add_argument("--add-term", action="append", help="공개 금지어 추가")
    c.add_argument("--goal", action="append", help="학습 목표(복습 우선순위에 반영)")
    c.add_argument("--public-repo")
    return p


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    a = parser().parse_args(argv)
    try:
        return a.fn(a) or 0
    except EpistemeError as e:
        print(f"오류: {e.message}" + (f"\n해결: {e.hint}" if e.hint else ""), file=sys.stderr)
        for d in e.details[:20]:
            print("  - " + (d.get("message") or f"{d.get('where')}: {d.get('rule')} {d.get('excerpt', '')}"), file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"오류: 파일을 찾을 수 없습니다: {e.filename}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
