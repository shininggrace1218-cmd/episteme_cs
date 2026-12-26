"""문서에 적은 명령이 실제로 동작하는지"""
import os
import subprocess
import sys

import pytest
from conftest import FIX, ROOT


def run(*a, ws=None, code=0, stdin=""):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.pop("EPISTEME_WORKSPACE", None)
    if ws:
        env["EPISTEME_WORKSPACE"] = str(ws)
    r = subprocess.run([sys.executable, "-m", "episteme", *map(str, a)], capture_output=True, text=True, encoding="utf-8", env=env, input=stdin, cwd=ROOT)
    assert r.returncode == code, r.stdout + r.stderr
    return r.stdout + r.stderr


def test_whole_cli_flow(tmp_path):
    w, repo = tmp_path / "내 작업공간", tmp_path / "repo"
    (repo / "public-data").mkdir(parents=True)
    assert "52개" in run("init", "--path", w, "--public-repo", repo, "--no-remember")
    assert "이미 초기화" in run("init", "--path", w, "--no-remember", code=1)
    assert "오류 0개" in run("validate", ws=w)
    f = FIX / "synthetic-2-explain.json"
    assert "아무것도 바꾸지 않았습니다" in run("import", "--dry-run", f, ws=w)
    assert "반영하지 않았습니다" in run("import", f, ws=w, stdin="n\n")
    assert "반영했습니다" in run("import", f, "--yes", ws=w)
    assert "이미 반영한" in run("import", f, "--yes", ws=w)
    assert "인덱싱" in run("review", ws=w)
    assert "EPISTEME_CONTEXT.md" in run("context", "인덱스", ws=w)
    assert "파생 뷰" in run("rebuild", ws=w)
    assert "2026-01 월간" in run("report", "month", "2026-01", ws=w)
    assert "백업했습니다" in run("backup", ws=w)
    assert "복원하지 않았습니다" in run("restore", "--dry-run", ws=w)
    assert "mastery:c-indexing" in run("publish", "--list", ws=w)
    assert "공개 자료 변경" in run("publish", "--dry-run", ws=w)
    assert not list((repo / "public-data").iterdir())
    assert "갱신했습니다" in run("publish", "--yes", ws=w)
    assert "통과" in run("validate", "--public", "--repo", repo)
    assert "만들었습니다" in run("export", "textbook", "--domain", "web-networking", "--html-only", ws=w)
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert "격리" in run("import", bad, "--yes", ws=w, code=1)


def test_private_workspace_cannot_live_in_repo():
    assert "공개 저장소 안에" in run("init", "--path", ROOT / "private", "--no-remember", code=1)
    assert not (ROOT / "private").exists()


def test_does_not_touch_non_empty_folder(tmp_path):
    (tmp_path / "x.txt").write_text("내 파일")
    assert "비어 있지" in run("init", "--path", tmp_path, "--no-remember", code=1)


@pytest.mark.parametrize("cmd", ["init", "validate", "context", "import", "review", "rebuild", "publish", "export", "report", "backup", "restore", "site", "admin", "mcp", "config"])
def test_help(cmd):
    assert "usage" in run(cmd, "--help")


def test_example_in_chatgpt_prompt_is_importable(ws):
    """ChatGPT에 주는 예시가 실제 검증을 통과해야 한다."""
    import json
    import re

    from episteme import package
    text = (ROOT / "prompts/LEARNING_SESSION_CLOSE.md").read_text(encoding="utf-8")
    r = package.preview(ws, re.search(r"```json\n(.*?)```", text, re.S).group(1))
    assert r["status"] == "ready", r["errors"]
    schema = json.loads((ROOT / "schemas/learning-update-package.schema.json").read_text(encoding="utf-8"))
    P = schema["properties"]
    item = lambda k, f: P[k]["items"]["properties"][f]
    for name, values in {"sections": item("concepts", "sections")["properties"], "relation_type": item("edges", "relation_type")["enum"], "evidence.kind": item("evidence", "kind")["enum"], "demonstrates": item("evidence", "demonstrates")["items"]["enum"],
                         "event_type": [e for e in item("learning_events", "event_type")["enum"] if e != "assessment_superseded"], "profile_patch.field": item("profile_patch", "field")["enum"], "ai_assistance": schema["$defs"]["assist"]["enum"]}.items():
        row = next(l for l in text.splitlines() if l.startswith(f"| `{name}`"))
        assert all(re.search(rf"\b{v}\b", row) for v in values), name
    assert len((ROOT / "prompts/CHATGPT_PROJECT_INSTRUCTIONS.md").read_text(encoding="utf-8")) < 4000


def test_example_package_and_docs_links():
    import re

    import jsonschema
    from episteme.util import load_json
    jsonschema.validate(load_json(ROOT / "schemas/examples/learning-update-package.example.json"), load_json(ROOT / "schemas/learning-update-package.schema.json"))
    for md in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", md.read_text(encoding="utf-8")):
            assert (md.parent / link).exists(), f"{md.name} → {link}"
