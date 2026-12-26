"""공개 경계: 승인된 것만 나가고, 비공개 정보는 어떤 산출물에도 없어야 한다"""
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from episteme import actions, export, package, publish, sitegen, vault
from episteme.scan import scan_text
from episteme.state import State
from episteme.util import EpistemeError, sha

C = "c-indexing"
SECRETS = ["가상 발언 원문", "synthetic-session", "나만 보는 메모입니다", "가상 사용자가 복습 질문에서"]


def approve(ws, *items, **k):
    return publish.approve(ws, [{"kind": i[0], "item_id": i[1], **(i[2] if len(i) > 2 else {})} for i in items], True, **k)


def push_files(ws):
    p = publish.plan_publish(ws)
    assert not p["blocked"], p["findings"]
    publish.apply_publish(ws, p["token"], True)
    return p


def all_items(ws):
    return [(r["kind"], r["item_id"], {"include": ["interests"]} if r["kind"] == "profile" else {}) for r in publish.candidates(State(ws)) if r["status"] != "published" and not r["problem"]]


@pytest.fixture
def memo(learned):
    n = State(learned).notes[C]
    n.set_section("my_notes", "나만 보는 메모입니다. 절대 공개 금지.")
    learned.path(n.rel).write_text(n.text(), encoding="utf-8")
    return learned


def read_all(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes().decode("utf-8", "ignore") for p in root.rglob("*") if p.is_file() and p.suffix not in (".woff2",) and ".git" not in p.parts}


def test_seed_publish_is_general_knowledge_only(ws, repo):
    push_files(ws)
    g = json.loads((repo / "public-data/knowledge_graph.json").read_text(encoding="utf-8"))
    assert len(g["nodes"]) == 52 and all(n["assessment"]["level"] == "U" and n["assessment"]["score"] is None for n in g["nodes"])
    assert publish.verify_public(repo) == []
    assert publish.plan_publish(ws)["changes"] == [], "바뀐 것이 없으면 생성 시각도 바뀌지 않는다"


def test_repository_seed_matches_fresh_workspace(ws, repo):
    """공개 저장소에 들어 있는 기본 자료는 누구의 PC에서 초기화해도 같아야 한다."""
    from conftest import ROOT
    committed = ROOT / "public-data/data_manifest.json"
    if not committed.exists() or "assessment" in (ROOT / "public-data/assessment_history.jsonl").read_text(encoding="utf-8"):
        pytest.skip("사용자가 공개한 자료가 들어 있음")
    push_files(ws)
    assert json.loads((repo / "public-data/data_manifest.json").read_text(encoding="utf-8"))["revision"] == json.loads(committed.read_text(encoding="utf-8"))["revision"]


def test_unapproved_private_data_never_leaves(memo, repo, tmp_path):
    push_files(memo)
    approve(memo, ("mastery", C))
    push_files(memo)
    sitegen.build(repo, tmp_path / "dist", "https://example.github.io/e/")
    st = State(memo)
    private_ids = [e["event_id"] for e in st.events] + list(st.evidence) + ["c-b-tree"] + list(st.growth) + list(st.questions) + list(st.projects)
    for root in (repo, tmp_path / "dist"):
        for name, text in read_all(root).items():
            for s in SECRETS + private_ids + ["B-트리", str(memo.root)]:
                assert s not in text, f"{s} → {name}"


def test_full_approval_flow(memo, repo, tmp_path):
    actions.assessment_action(memo, State(memo).summary(C)["points"][0]["assessment_id"], "human_review")
    approve(memo, *all_items(memo))
    push_files(memo)
    out = tmp_path / "dist"
    r = sitegen.build(repo, out, "https://example.github.io/e/")
    assert sitegen.check_links(out) == [] and r["pages"] > 60
    page = (out / "concepts/indexing/index.html").read_text(encoding="utf-8")
    assert "평가 이력을 표로 보기" in page and "49" in page and "74" in page
    for name, text in {**read_all(repo), **read_all(out)}.items():
        for s in [*SECRETS, str(memo.root)]:
            assert s not in text, f"{s} → {name}"
    rows = [json.loads(x) for x in (repo / "public-data/assessment_history.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["score"] for r in rows if r["concept_id"] == C] == [71.4, 48.8, 73.8]
    assert all(e["summary_note"].startswith("공개용 요약") for e in json.loads((repo / "public-data/evidence_index.json").read_text(encoding="utf-8"))["evidence"])


def test_leak_check_catches_injected_private_data(memo, monkeypatch):
    """검사기 자체가 살아 있는지: 결과물에 비공개 자료를 일부러 섞는다."""
    real, st = publish.project, State(memo)
    ev = next(iter(st.evidence.values()))
    for leak, rule in ((st.events[0]["event_id"], "승인되지 않은 ID"), (ev["content"], "비공개 근거 원문"), ("나만 보는 메모입니다. 절대 공개 금지.", "비공개 나의 메모"), (str(memo.root), "비공개 작업공간 경로")):
        def tainted(*a, _leak=leak, **k):
            files = real(*a, **k)
            files["public-content/concepts/sql.md"] += _leak
            return files
        monkeypatch.setattr(publish, "project", tainted)
        p = publish.plan_publish(memo)
        assert p["blocked"] and rule in {f["rule"] for f in p["findings"]}


def test_change_requires_reapproval_and_old_version_stays(ws, repo):
    push_files(ws)
    n = State(ws).notes[C]
    n.set_section("definition", "승인하지 않은 새 정의 문장")
    ws.path(n.rel).write_text(n.text(), encoding="utf-8")
    row = next(r for r in publish.candidates(State(ws)) if r["kind"] == "concept" and r["item_id"] == C)
    assert row["status"] == "changed" and publish.plan_publish(ws)["changes"] == []
    approve(ws, ("concept", C))
    push_files(ws)
    assert "승인하지 않은 새 정의 문장" in (repo / "public-content/concepts/indexing.md").read_text(encoding="utf-8")


def test_revoke_removes_everything_connected(ws, repo):
    push_files(ws)
    publish.revoke(ws, [{"kind": "concept", "item_id": C}])
    push_files(ws)
    assert not (repo / "public-content/concepts/indexing.md").exists()
    assert all(C not in t for t in read_all(repo).values())


def test_approval_needs_acknowledgement_and_token(ws):
    with pytest.raises(EpistemeError):
        publish.approve(ws, [{"kind": "concept", "item_id": C}], False)
    with pytest.raises(EpistemeError):
        publish.apply_publish(ws, publish.plan_publish(ws)["token"], False)
    with pytest.raises(EpistemeError):
        publish.apply_publish(ws, "wrong", True)


@pytest.mark.parametrize("leak", ["AKIA" + "ABCDEFGHIJKLMNOP", "ghp_" + "a" * 36, "password = hunter2hunter2", r"C:\Users\someone\secret.xlsx", r"\\fileserver\share$\plan", "900101-1234567", "postgres://user:pw123@db.example.com/x", "가상전자"])
def test_secrets_block_approval(ws, leak):
    ws.save_config(sensitive_terms=["가상전자"])
    n = State(ws).notes[C]
    n.set_section("example", f"예시 {leak} 입니다")
    ws.path(n.rel).write_text(n.text(), encoding="utf-8")
    with pytest.raises(EpistemeError, match="공개할 수 없는"):
        approve(ws, ("concept", C))


def test_scan_has_no_false_alarm_on_seed(ws):
    st = State(ws)
    assert [f for n in st.notes.values() for f in scan_text(n.body, n.rel) if f["severity"] == "block"] == []


def test_term_added_after_approval_blocks_publish(ws):
    ws.save_config(sensitive_terms=["B-tree"])
    assert publish.plan_publish(ws)["blocked"]


def test_manual_tampering_of_public_files_is_detected(ws, repo):
    push_files(ws)
    p = repo / "public-content/concepts/indexing.md"
    p.write_text(p.read_text(encoding="utf-8") + "몰래 추가", encoding="utf-8")
    (repo / "public-data/extra.json").write_text("{}", encoding="utf-8")
    rules = {x["rule"] for x in publish.verify_public(repo)}
    assert {"승인 절차를 거치지 않은 변경", "승인 목록에 없는 파일"} <= rules


def test_git_commit_contains_only_public_dirs(ws, repo, monkeypatch):
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}.items():
        monkeypatch.setenv(k, v)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "other.txt").write_text("올리면 안 되는 파일")
    subprocess.run(["git", "add", "other.txt"], cwd=repo, check=True)
    push_files(ws)
    with pytest.raises(EpistemeError):
        publish.git_commit(ws, "x", False)
    r = publish.git_commit(ws, "공개", True)
    assert r["committed"] and all(f.startswith(("public-content/", "public-data/")) for f in r["files"])
    with pytest.raises(EpistemeError, match="연결된 GitHub"):
        publish.git_push(ws, True)
    remote = repo.parent / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=repo, check=True)
    with pytest.raises(EpistemeError):
        publish.git_push(ws, False)
    assert publish.git_push(ws, True)["pushed"]
    names = subprocess.run(["git", "ls-tree", "-r", "--name-only", "main"], cwd=remote, capture_output=True, text=True).stdout
    assert "other.txt" not in names and "public-data/profile.json" in names


def test_machine_readable_outputs(memo, repo, tmp_path):
    approve(memo, *all_items(memo))
    push_files(memo)
    out, base = tmp_path / "d", "https://example.github.io/e/"
    sitegen.build(repo, out, base)
    m = json.loads((out / "data/data_manifest.json").read_text(encoding="utf-8"))
    for f in m["files"]:
        assert f["url"].startswith(base) and sha((out / f["url"][len(base):]).read_bytes()) == f["sha256"], f["path"]
    urls = [e.text for e in ET.parse(out / "sitemap.xml").iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert len(urls) == len(set(urls)) and all((out / u[len(base):] / "index.html").is_file() for u in urls)
    rss = ET.parse(out / "feed.xml")
    assert len(rss.findall(".//item")) == 1
    for u in re.findall(r"\((https://example[^)]+)\)", (out / "llms.txt").read_text(encoding="utf-8")):
        t = out / u[len(base):]
        assert t.is_file() or (t / "index.html").is_file(), u
    for p in out.rglob("*.html"):
        for ld in re.findall(r'<script type="application/ld\+json">(.*?)</script>', p.read_text(encoding="utf-8"), re.S):
            assert json.loads(ld)["@context"] == "https://schema.org"
    assert "Person" in (out / "about/index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("base", ["https://u.github.io/repo/", "https://u.github.io/"])
def test_base_path(ws, repo, tmp_path, base):
    push_files(ws)
    sitegen.build(repo, tmp_path / "d", base)
    assert sitegen.check_links(tmp_path / "d") == []
    t = (tmp_path / "d/404.html").read_text(encoding="utf-8")
    assert f'href="{base[len("https://u.github.io"):]}assets/site.css' in t


def test_unsafe_html_is_neutralised(ws, repo, tmp_path):
    n = State(ws).notes[C]
    n.set_section("example", '<script>alert(1)</script><img src=x onerror=alert(1)> [x](javascript:alert(1)) **굵게** </script><!--')
    n.meta["description"] = '"><script>alert(2)</script>'
    ws.path(n.rel).write_text(n.text(), encoding="utf-8")
    approve(ws, ("concept", C))
    push_files(ws)
    sitegen.build(repo, tmp_path / "d", "https://example.github.io/e/")
    for f in (tmp_path / "d").rglob("*.html"):
        t = f.read_text(encoding="utf-8")
        assert "<script>alert" not in t and "<img src=x" not in t and 'href="javascript' not in t, f


def test_public_pdf_uses_public_projection_only(memo, repo, tmp_path, chrome):
    if not chrome:
        pytest.skip("브라우저 없음")
    approve(memo, ("mastery", C))
    push_files(memo)
    r = export.run(None, "textbook", scope="public", domain="data-systems", out_dir=tmp_path / "x", repo=repo)
    html = Path(r["files"][0]).read_text(encoding="utf-8")
    assert len(r["files"]) == 2, r["note"]
    assert all(s not in html for s in SECRETS + ["오개념과 교정", "B-트리"])
    pdf = Path(r["files"][1]).read_bytes()
    assert pdf.startswith(b"%PDF") and str(memo.root).encode() not in pdf
    try:
        text = subprocess.run(["pdftotext", r["files"][1], "-"], capture_output=True, text=True, timeout=60).stdout
    except FileNotFoundError:
        return
    assert "인덱싱" in text and "작동 원리" in text and "\ufffd" not in text and all(s not in text for s in SECRETS)


def test_ci_verification_of_this_repository():
    from conftest import ROOT
    if not (ROOT / "public-data/data_manifest.json").exists():
        pytest.skip("공개 자료 없음")
    assert publish.verify_public(ROOT) == []


def test_no_private_files_tracked_in_repository():
    from conftest import ROOT
    r = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        pytest.skip("Git 저장소 아님")
    bad = [f for f in r.stdout.splitlines() if re.search(r"(^|/)(vault|ledger|approvals|backups|\.episteme|\.local)/|episteme\.workspace\.json$|(^|/)\.env$", f)]
    assert bad == []
