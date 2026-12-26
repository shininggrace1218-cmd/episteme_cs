"""합성 노드로 실제 처리 시간을 잰다. 사용: python scripts/benchmark.py 2000"""
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path

from episteme import context, ledger, package, publish, sitegen, vault
from episteme.state import State
from episteme.workspace import Workspace

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
random.seed(7)
tmp = Path(tempfile.mkdtemp(prefix="episteme-bench-"))
(tmp / "repo/public-data").mkdir(parents=True)
ws = Workspace.create(tmp / "ws", public_repo=str(tmp / "repo"))
out = {"nodes": n}


def timed(name, fn):
    t = time.perf_counter()
    r = fn()
    out[name] = round(time.perf_counter() - t, 2)
    return r


def make():
    doms = ["computer-systems", "data-systems", "web-networking", "software-engineering", "mathematics"]
    with ws.transaction("bench") as tx:
        for i in range(n):
            note = vault.Note(f"vault/01_KNOWLEDGE/합성/합성 개념 {i}.md", {"id": f"c-syn-{i}", "slug": f"syn-{i}", "title": f"합성 개념 {i}", "title_en": f"Synthetic {i}", "aliases": [], "domain": doms[i % 5], "tags": [], "description": "성능 측정용 합성 노드", "origin": "seed", "created_at": vault.SEED_AT, "updated_at": vault.SEED_AT}, "")
            for k in ("definition", "why", "mechanism"):
                note.set_section(k, f"합성 문장 {i} {k} " * 12)
            tx.write(note.rel, note.text())
        ledger.append(tx, "edges", *[vault.edge_record(f"c-syn-{random.randrange(max(1, i))}", f"c-syn-{i}", "prerequisite_of", at=vault.SEED_AT, provenance={"origin": "seed"}) for i in range(1, n) for _ in range(2)])
        publish.approve_seed(tx, State(tx))


timed("create", make)


def rebuild():
    with ws.transaction("rebuild") as tx:
        vault.rebuild(tx)


timed("first_rebuild", rebuild)
timed("rebuild_again", rebuild)
pkg = json.dumps({"schema_version": "1.0", "package_id": "pkg-bench-1", "created_at": "2026-01-01", "evidence": [{"ref": "e", "kind": "user_explanation", "demonstrates": ["explanation"], "occurred_at": "2026-01-01", "content": "합성 근거", "ai_assistance": "none"}],
                  "assessments": [{"concept_ref": f"c-syn-{i}", "assessed_at": "2026-01-01", "evidence_refs": ["e"], "dimensions": {"recognition": {"score": 70}, "mechanism": {"score": 60}}} for i in range(min(300, n))]})
p = timed("import_preview", lambda: package.preview(ws, pkg))
timed("import_apply", lambda: package.apply(ws, pkg, p["token"]))
timed("context", lambda: context.build(ws, "합성 개념 77"))
plan = timed("publish_plan", lambda: publish.plan_publish(ws))
timed("publish_apply", lambda: publish.apply_publish(ws, plan["token"], True))
timed("site_build", lambda: sitegen.build(tmp / "repo", tmp / "site", "http://127.0.0.1/"))
out["search_index_kb"] = (tmp / "site/assets/search_index.json").stat().st_size // 1024
try:
    import functools
    import http.server
    import threading

    from playwright.sync_api import sync_playwright

    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(tmp / "site")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        g = b.new_page()
        t = time.perf_counter()
        g.goto(f"http://127.0.0.1:{s.server_address[1]}/atlas/")
        g.wait_for_function("window.__atlas", timeout=60000)
        out["atlas_ready"] = round(time.perf_counter() - t, 2)
        out["atlas_visible"] = g.evaluate("window.__atlas.state.visible")
        t = time.perf_counter()
        g.select_option("#a-domain", "mathematics")
        g.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        out["atlas_domain_filter"] = round(time.perf_counter() - t, 2)
        out["atlas_domain_visible"] = g.evaluate("window.__atlas.state.visible")
        g.keyboard.press("Escape")
        g.click("#search-open")
        g.fill("#q", "개념 77")
        g.wait_for_selector("#search-results a")
        t = time.perf_counter()
        g.fill("#q", "합성 문장 5")
        g.wait_for_function("document.querySelector('#search-status').textContent.includes('개를')")
        out["search_query"] = round(time.perf_counter() - t, 3)
        b.close()
except ImportError:
    out["browser"] = "Playwright 없음"
print(json.dumps(out, ensure_ascii=False, indent=1))
