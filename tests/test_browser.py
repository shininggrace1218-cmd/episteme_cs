"""실제 Chromium으로 확인하는 화면 동작. 핵심 시나리오를 관리 화면에서 공개 사이트까지 한 번에 따라간다."""
import functools
import http.server
import json
import subprocess
import threading

import pytest
from conftest import FIX, ROOT, STEPS

from episteme import admin_server, growth, publish, sitegen
from episteme.state import State

pw = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.browser
C = "c-indexing"


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except pw.Error as e:
            pytest.skip(f"Chromium을 실행할 수 없음: {str(e)[:80]}")
        yield b
        b.close()


def serve_dir(root):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(root)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}"


def page_of(browser, w=1280, h=900, **k):
    ctx = browser.new_context(viewport={"width": w, "height": h}, locale="ko-KR", timezone_id="Asia/Seoul", **k)
    p = ctx.new_page()
    p.errors = []
    p.on("pageerror", lambda e: p.errors.append(str(e)))
    p.on("console", lambda m: p.errors.append(m.text) if m.type == "error" else None)
    return p


@pytest.fixture
def site(learned, repo, tmp_path):
    items = [{"kind": r["kind"], "item_id": r["item_id"], "include": ["interests"] if r["kind"] == "profile" else None} for r in publish.candidates(State(learned)) if r["status"] != "published" and not r["problem"]]
    publish.approve(learned, items, True)
    publish.apply_publish(learned, publish.plan_publish(learned)["token"], True)
    s, url = serve_dir(tmp_path)
    sitegen.build(repo, tmp_path / "episteme", url + "/episteme/")
    yield url + "/episteme/"
    s.shutdown()


def test_whole_journey_in_admin(ws, repo, browser):
    """질문 → 설명(승급 없음) → 스스로 설명(상승) → 오개념(하락) → 정정·재검증 → 일기 수정 → 공개 승인 → 공개 페이지"""
    srv, _ = admin_server.serve(ws, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    p = page_of(browser)
    p.goto(base)
    expect = pw.expect
    expect(p.get_by_role("heading", name="현황")).to_be_visible()
    levels = []
    for i, step in enumerate(STEPS):
        p.goto(base + "#/import")
        expect(p.get_by_role("heading", name="학습 반영")).to_be_visible()
        if i % 2:  # 파일과 붙여넣기 두 경로를 번갈아 쓴다
            p.set_input_files("#file", FIX / f"synthetic-{step}.json")
        else:
            p.fill("#raw", "정리했습니다.\n```json\n" + (FIX / f"synthetic-{step}.json").read_text(encoding="utf-8") + "\n```")
            p.click("#prev")
        p.click("#apply")
        expect(p.get_by_text("반영했습니다.", exact=True)).to_be_visible()
        s = State(ws).summary(C)
        levels.append((s["level"], s["score"]))
    assert [x[0] for x in levels] == ["U", "L2", "L1", "L2"] and levels[1][1] > levels[2][1] < levels[3][1]
    p.goto(base + "#/import")
    p.fill("#raw", (FIX / "synthetic-2-explain.json").read_text(encoding="utf-8"))
    p.click("#prev")
    expect(p.get_by_text("이미 반영한 패키지입니다")).to_be_visible()

    growth_note = next(iter(State(ws).growth.values()))
    p.goto(base + "#/editor")
    p.get_by_role("button", name=growth_note.meta["title"]).click()
    t = p.locator("#text")
    expect(t).to_be_visible()
    t.fill(t.input_value() + "\n직접 덧붙인 문장이다.\n")
    p.click("#save")
    expect(p.locator("#toast")).to_contain_text("저장했습니다")
    p.click("#orig")
    expect(p.locator("#cmp ins", has_text="덧붙인")).to_be_visible()

    p.goto(base + "#/publish")
    p.click("#all")
    p.click("#appr")
    p.locator("#ask button.primary").click()
    assert p.locator("#ask").is_visible(), "확인란을 표시하지 않으면 승인되지 않는다"
    p.check("#ask [name=ack]")
    p.locator("#ask button.primary").click()
    expect(p.locator("#toast")).to_contain_text("승인했습니다")
    p.click("#site")
    expect(p.locator("iframe")).to_be_visible()
    expect(p.frame_locator("iframe").get_by_role("heading", name="A mind in the making.")).to_be_visible()
    p.click("#plan")
    expect(p.get_by_text("자동 검사에서 막을 문제는 없었습니다")).to_be_visible()
    p.click("#write")
    p.locator("#ask button.primary").click()
    expect(p.locator("#toast")).to_contain_text("갱신했습니다")
    g = json.loads((repo / "public-data/knowledge_graph.json").read_text(encoding="utf-8"))
    assert next(n for n in g["nodes"] if n["id"] == C)["assessment"]["level"] == "L2"
    essay = next((repo / "public-content/growth").glob("*.md")).read_text(encoding="utf-8")
    assert "직접 덧붙인 문장이다." in essay and "user_edited: true" in essay
    assert not any("가상 발언 원문" in f.read_text(encoding="utf-8") for f in repo.rglob("*") if f.is_file())
    assert p.errors == []
    srv.shutdown()


def test_admin_other_screens_work(learned, browser):
    srv, _ = admin_server.serve(learned, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, expect = f"http://127.0.0.1:{srv.server_address[1]}/", pw.expect
    p = page_of(browser, accept_downloads=True)
    p.goto(base + "#/context")
    p.fill("#cq", "인덱스")
    p.click("#mk")
    expect(p.locator("#out textarea")).to_have_value(__import__("re").compile("base_revision: rev-"))
    with p.expect_download() as d:
        p.click("#dl")
    assert d.value.suggested_filename == "EPISTEME_CONTEXT.md"
    p.goto(base + "#/assessment")
    p.locator("details.change").first.locator("summary").first.click()
    p.locator("[data-act=supersede]").first.click()
    p.fill("#ask [name=reason]", "힌트가 많았음")
    p.locator("#ask button.primary").click()
    expect(p.locator(".tag.changed").first).to_be_visible()
    assert len(State(learned).summary(C)["points"]) == 2
    p.goto(base + "#/export")
    p.select_option("#w", "log")
    p.click("#go")
    expect(p.locator("#files a").first).to_be_visible(timeout=60000)
    p.goto(base + "#/backup")
    p.click("#mk")
    expect(p.locator("#toast")).to_contain_text("백업했습니다")
    p.locator("[data-n]").last.click()
    expect(p.locator("#rs")).to_be_visible()
    p.goto(base)
    p.click("#check")
    expect(p.get_by_text("문제가 없습니다.")).to_be_visible()
    p.click("#rebuild")
    expect(p.locator("#toast")).to_contain_text("맞췄습니다")
    assert p.errors == []
    srv.shutdown()


def atlas(p):
    p.wait_for_function("window.__atlas")
    return p.evaluate("window.__atlas.state")


def test_atlas_filters_click_and_views(site, browser):
    p = page_of(browser)
    p.goto(site + "atlas/")
    n = atlas(p)["total"]
    assert n == 53 == atlas(p)["visible"]
    p.locator('.chip[data-state="unknown"]').click()
    assert atlas(p)["visible"] == 1
    p.locator('.chip[data-state="unknown"]').click()
    p.select_option("#a-domain", "data-systems")
    assert atlas(p)["visible"] == 17
    p.select_option("#a-rel", "is_a")
    assert 0 < atlas(p)["visible"] < 17
    p.click("#a-reset")
    p.select_option("#a-ver", "ai")
    assert atlas(p)["visible"] == 1
    p.click("#a-reset")
    p.fill("#a-date", "2026-01-06")
    p.locator('.chip[data-state="unknown"]').click()
    assert atlas(p)["visible"] == 0, "평가 이전 날짜에는 모두 미확인"
    p.click("#a-reset")
    p.wait_for_timeout(100)
    x, y = p.evaluate("window.__atlas.at('indexing')")
    box = p.locator("#stage canvas").bounding_box()
    p.mouse.click(box["x"] + x, box["y"] + y)
    assert atlas(p)["selected"] == "indexing"
    pw.expect(p.locator("#detail")).to_contain_text("L2 자기 언어로 설명")
    p.get_by_role("button", name="주변만 보기").click()
    assert atlas(p)["local"] == C and atlas(p)["visible"] < 10
    few = atlas(p)["visible"]
    p.select_option("#detail .dep", "2")
    assert atlas(p)["visible"] > few
    p.get_by_role("button", name="전체 지도로").click()
    k = atlas(p)["k"]
    p.get_by_role("button", name="확대").click()
    assert atlas(p)["k"] > k
    p.locator("#stage canvas").focus()
    p.keyboard.press("ArrowRight")
    assert atlas(p)["selected"] not in (None, "indexing")
    p.locator('[data-view="table"]').click()
    assert p.locator("#tableview tbody tr").count() == 53
    p.fill("#a-find", "Parquet")
    assert atlas(p)["selected"] == "parquet"
    p.locator('[data-view="map"]').click()
    p.locator("#detail .btn").click()
    pw.expect(p.get_by_role("heading", level=1)).to_have_text("Parquet")
    assert p.errors == []


def test_search_analytics_timeline_tree(site, browser):
    p, expect = page_of(browser), pw.expect
    p.goto(site)
    p.keyboard.press("/")
    p.fill("#q", "색인")
    expect(p.locator("#search-results a").first).to_have_text("인덱싱")
    p.locator("#search-results a").first.click()
    expect(p.get_by_role("heading", level=1)).to_have_text("인덱싱")
    assert p.locator(".chart .pt").count() == 3
    p.locator(".chart .pt").nth(1).focus()
    expect(p.locator("#tip")).to_contain_text("2026-01-20")
    p.goto(site + "analytics/")
    expect(p.locator('[data-metric="retention"]')).to_contain_text("자료 부족")
    expect(p.locator("#n-changes")).to_contain_text("하락")
    p.fill("#n-end", "2026-01-10")
    expect(p.locator("#n-changes")).not_to_contain_text("하락")
    p.goto(site + "timeline/")
    p.fill("#s-date", "2026-01-21")
    expect(p.locator("#s-out")).to_contain_text("L1 49")
    p.fill("#s-date", "2026-01-10")
    expect(p.locator("#s-out")).to_contain_text("L2 71")
    p.locator('[data-group="questions"]').click()
    assert p.locator(".ev:visible").count() == 1
    p.goto(site + "tree/")
    p.fill("#t-find", "스레드")
    expect(p.locator(".tree .hit").first).to_be_visible()
    p.click("#t-close")
    assert p.locator(".tree details[open]").count() == 0
    p.goto(site + "journal/")
    p.fill("#j-find", "없는글")
    expect(p.locator("#j-status")).to_contain_text("없습니다")
    assert p.errors == []


PAGES = ["", "atlas/", "tree/", "analytics/", "journal/", "timeline/", "library/", "library/data-systems/", "questions/", "projects/", "about/", "data/", "concepts/indexing/", "404.html"]


@pytest.mark.parametrize("w,h,scheme", [(390, 844, "light"), (390, 844, "dark"), (1280, 900, "light"), (1280, 900, "dark")])
def test_every_page_fits_and_has_no_errors(site, browser, w, h, scheme):
    p = page_of(browser, w, h, color_scheme=scheme, has_touch=w < 500)
    for path in PAGES:
        p.goto(site + path)
        p.wait_for_load_state("networkidle")
        info = p.evaluate("""() => ({
          over: document.documentElement.scrollWidth - innerWidth, h1: document.querySelectorAll('h1').length,
          names: [...document.querySelectorAll('button, a, input, select')].filter(e => e.offsetParent && !(e.innerText || '').trim() && !e.getAttribute('aria-label') && !e.labels?.length && !e.querySelector('[aria-label]')).map(e => e.outerHTML.slice(0, 90)),
          font: document.fonts.check('16px "IBM Plex Sans KR"', '가나다') })""")
        assert info["over"] <= 0 and info["h1"] == 1 and info["names"] == [] and info["font"], (path, info)
    assert p.errors == []


def test_text_contrast(site, browser):
    js = """() => { const c = document.createElement('canvas').getContext('2d', {willReadFrequently: true}); const rgb = s => { c.clearRect(0,0,1,1); c.fillStyle = s; c.fillRect(0,0,1,1); return [...c.getImageData(0,0,1,1).data]; };
      const L = v => { const f = v.slice(0,3).map(x => { x /= 255; return x <= .03928 ? x/12.92 : ((x+.055)/1.055)**2.4; }); return .2126*f[0]+.7152*f[1]+.0722*f[2]; }; const bad = [];
      for (const e of document.querySelectorAll('body *')) { if (!e.offsetParent || ![...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())) continue; let b = e, bg = [255,255,255,0]; while (b) { const x = rgb(getComputedStyle(b).backgroundColor); if (x[3] === 255) { bg = x; break; } b = b.parentElement; }
        const s = getComputedStyle(e), a = L(rgb(s.color)), d = L(bg), r = (Math.max(a,d)+.05)/(Math.min(a,d)+.05), big = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.6 && s.fontWeight >= 600); if (r < (big ? 3 : 4.5)) bad.push([e.className, e.textContent.trim().slice(0,30), r.toFixed(2)]); } return bad; }"""
    for scheme in ("light", "dark"):
        p = page_of(browser, color_scheme=scheme)
        for path in ("", "concepts/indexing/", "analytics/", "data/"):
            p.goto(site + path)
            p.wait_for_load_state("networkidle")
            assert p.evaluate(js) == [], (scheme, path)


def test_print_pdf_is_a4_with_korean(site, browser, tmp_path):
    p = page_of(browser)
    p.goto(site + "library/data-systems/")
    p.evaluate("document.fonts.ready")
    pdf = tmp_path / "b.pdf"
    p.pdf(path=pdf, prefer_css_page_size=True, print_background=True)
    try:
        info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
        text = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True).stdout
    except FileNotFoundError:
        pytest.skip("poppler 없음")
    assert "A4" in info and "인덱싱" in text and "내려받기" not in text


def test_browser_metrics_match_python(learned, site, browser):
    """웹에서 계산한 지표가 Core와 같아야 한다."""
    p = page_of(browser)
    p.goto(site + "analytics/")
    p.wait_for_load_state("networkidle")
    for end in ("", "2026-01-10", "2026-01-21"):
        js = p.evaluate("async end => { const m = await EP.load('../'); return EP.metrics(m, { end }); }", end)
        py = growth.metrics(State(learned), None, end or None)["metrics"]
        assert {k: v["value"] for k, v in js.items()} == {k: v["value"] for k, v in py.items()}, end


def test_offline_data_failure_is_explained(site, browser):
    p = page_of(browser)
    p.route("**/data/*.json*", lambda r: r.abort())
    p.goto(site + "atlas/")
    pw.expect(p.locator("#a-note")).to_contain_text("불러오지 못했습니다")
