import json
import os
import shutil
from pathlib import Path

import pytest

from episteme import package, vault
from episteme.util import REPO_ROOT
from episteme.workspace import Workspace

FIX = Path(__file__).parent / "fixtures"
STEPS = ["1-question", "2-explain", "3-review", "4-correct"]


def raw(step):
    return (FIX / f"synthetic-{step}.json").read_text(encoding="utf-8")


def edited(step, **changes):
    p = json.loads(raw(step))
    p.update(changes)
    return json.dumps(p, ensure_ascii=False)


@pytest.fixture(scope="session")
def _template(tmp_path_factory):
    """초기화된 작업공간 원본. 각 테스트는 복사본을 쓴다."""
    root = tmp_path_factory.mktemp("tpl") / "ws"
    ws = Workspace.create(root, public_repo=str(tmp_path_factory.mktemp("tplrepo")))
    with ws.transaction("init") as tx:
        vault.install_seed(tx)
        vault.rebuild(tx)
    return root


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "public repo 공개"
    (r / "public-content").mkdir(parents=True)
    (r / "public-data").mkdir()
    return r


@pytest.fixture
def ws(_template, tmp_path, repo):
    root = tmp_path / "비공개 작업공간"
    shutil.copytree(_template, root)
    w = Workspace(root)
    w.save_config(public_repo=str(repo))
    return w


@pytest.fixture
def learned(ws):
    """핵심 시나리오 네 단계를 모두 반영한 작업공간"""
    for s in STEPS:
        r = package.apply(ws, raw(s))
        assert r["status"] == "applied", r["errors"]
    return ws


@pytest.fixture(scope="session")
def chrome():
    for c in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if c and Path(c).exists():
            return c
    return None


ROOT = REPO_ROOT
