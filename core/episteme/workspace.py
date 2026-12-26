"""비공개 작업공간: 경로 경계, 잠금, 원자적 트랜잭션, 충돌 감지, 장애 복구."""
from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import SCHEMA_VERSION
from .util import REPO_ROOT, EpistemeError, dump_json, now_iso, sha

CONFIG = "episteme.workspace.json"
POINTER = REPO_ROOT / ".local" / "workspace.json"
DIRS = [
    "vault/00_HOME", "vault/01_KNOWLEDGE", "vault/02_QUESTIONS", "vault/03_LEARNING_LOG",
    "vault/04_REVIEWS", "vault/05_TEXTBOOKS", "vault/06_GROWTH_CHRONICLE", "vault/07_LEARNER_PROFILE",
    "evidence", "inbox", "inbox/quarantine", "archive/applied", "archive/rejected", "archive/note_versions",
    "ledger", "approvals", "backups", "context", "exports", "logs", ".episteme",
]


class ConcurrentEdit(EpistemeError):
    pass


def _fsync_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _replace(src: Path, dst: Path):  # 테스트에서 장애를 주입하는 지점
    dst.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError:  # Windows에서 다른 프로그램이 잠시 잡고 있는 경우
            if attempt == 4:
                raise
            time.sleep(0.15)


def inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


class Workspace:
    def __init__(self, root, recover: bool = True):
        self.root = Path(root).expanduser().resolve()
        cfg = self.root / CONFIG
        if not cfg.is_file():
            raise EpistemeError(f"작업공간이 아닙니다: {self.root}", "먼저 `python -m episteme init --path <폴더>`를 실행하세요.")
        self.config = json.loads(cfg.read_text(encoding="utf-8"))
        major = str(self.config.get("schema_version", "0")).split(".")[0]
        if int(major) > int(SCHEMA_VERSION.split(".")[0]):
            raise EpistemeError("작업공간이 더 새로운 버전으로 만들어졌습니다.", "EPISTEME 코드를 최신으로 업데이트하세요. 낮은 버전으로 되돌려 쓰는 것은 지원하지 않습니다.")
        self.tz = self.config.get("timezone", "Asia/Seoul")
        if recover:
            self.recover()

    # ---- 생성과 찾기 ----
    @classmethod
    def create(cls, root, timezone: str = "Asia/Seoul", public_repo: str | None = None, allow_inside_repo=False):
        root = Path(root).expanduser().resolve()
        if inside(root, REPO_ROOT) and not allow_inside_repo:
            raise EpistemeError("비공개 작업공간을 공개 저장소 안에 만들 수 없습니다.", f"저장소 밖의 폴더를 지정하세요. 예: {REPO_ROOT.parent / 'EPISTEME_PRIVATE'}")
        for p in [root, *root.parents]:
            if (p / ".git").exists() and not allow_inside_repo:
                raise EpistemeError(f"Git 저장소 안에는 만들 수 없습니다: {p}", "Git으로 관리되지 않는 폴더를 지정하세요.")
        if (root / CONFIG).exists():
            raise EpistemeError("이미 초기화된 작업공간입니다.", "다른 폴더를 지정하거나 기존 작업공간을 그대로 사용하세요.")
        if root.exists() and any(root.iterdir()):
            raise EpistemeError("폴더가 비어 있지 않습니다.", "기존 파일을 보호하기 위해 빈 폴더 또는 새 폴더만 사용합니다.")
        for d in DIRS:
            (root / d).mkdir(parents=True, exist_ok=True)
        cfg = {
            "schema_version": SCHEMA_VERSION, "workspace_id": "ws-" + uuid.uuid4().hex[:12],
            "created_at": now_iso(timezone), "timezone": timezone,
            "public_repo": str(Path(public_repo).resolve()) if public_repo else str(REPO_ROOT),
            "active_rubric": "v1", "sensitive_terms": [], "goals": [],
        }
        _fsync_write(root / CONFIG, dump_json(cfg).encode())
        return cls(root)

    @classmethod
    def locate(cls, explicit=None):
        path = explicit or os.environ.get("EPISTEME_WORKSPACE")
        if not path and POINTER.is_file():
            path = json.loads(POINTER.read_text(encoding="utf-8")).get("path")
        if not path:
            raise EpistemeError("비공개 작업공간이 아직 없습니다.", "`python -m episteme init --path <폴더>`로 먼저 만드세요.")
        return cls(path)

    def remember(self):
        POINTER.parent.mkdir(exist_ok=True)
        POINTER.write_text(dump_json({"path": str(self.root)}), encoding="utf-8")

    def save_config(self, **changes):
        self.config.update(changes)
        tmp = self.root / (CONFIG + ".tmp")
        _fsync_write(tmp, dump_json(self.config).encode())
        _replace(tmp, self.root / CONFIG)

    # ---- 읽기 ----
    def path(self, rel: str) -> Path:
        rel = str(rel).replace("\\", "/")
        if rel.startswith("/") or ":" in rel.split("/")[0] or ".." in rel.split("/") or "\x00" in rel:
            raise EpistemeError("허용되지 않는 경로입니다.", "작업공간 밖의 파일은 다룰 수 없습니다.")
        p = self.root / rel
        if not inside(p, self.root):
            raise EpistemeError("허용되지 않는 경로입니다.", "작업공간 밖을 가리키는 링크가 있습니다.")
        return p

    def read_text(self, rel: str) -> str | None:
        p = self.path(rel)
        return p.read_bytes().decode("utf-8-sig").replace("\r\n", "\n") if p.is_file() else None

    def list(self, prefix: str, suffix: str = "") -> list[str]:
        base = self.path(prefix)
        if not base.is_dir():
            return []
        return sorted(p.relative_to(self.root).as_posix() for p in base.rglob("*")
                      if p.is_file() and p.name.endswith(suffix) and inside(p, self.root))

    def log(self, kind: str, message: str, **extra):
        line = json.dumps({"at": now_iso(self.tz), "kind": kind, "message": message, **extra}, ensure_ascii=False)
        with open(self.path("logs/operations.jsonl"), "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")

    # ---- 잠금 ----
    @contextmanager
    def lock(self, timeout: float = 10):
        path = self.root / ".episteme" / "lock"
        deadline = time.time() + timeout
        while True:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except (FileExistsError, PermissionError):
                try:
                    stale = time.time() - path.stat().st_mtime > 600
                except OSError:
                    continue
                if stale:
                    path.unlink(missing_ok=True)
                    continue
                if time.time() > deadline:
                    raise EpistemeError("다른 작업이 진행 중입니다.", "잠시 후 다시 시도하세요. 비정상 종료 뒤라면 10분 후 잠금이 자동으로 풀립니다.")
                time.sleep(0.1)
        try:
            yield
        finally:
            path.unlink(missing_ok=True)

    @contextmanager
    def transaction(self, label: str):
        with self.lock():
            self.recover()
            tx = Tx(self, label)
            yield tx
            tx.commit()

    def recover(self) -> list[str]:
        """중단된 트랜잭션을 원래 상태로 되돌린다. 앞부분만 반영된 상태를 남기지 않는다."""
        base = self.root / ".episteme" / "tx"
        restored = []
        if not base.is_dir():
            return restored
        for d in sorted(base.iterdir()):
            journal = d / "journal.json"
            state = None
            if journal.is_file():
                try:
                    state = json.loads(journal.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    state = None  # 저널을 쓰다 중단: 아직 아무 파일도 바꾸지 않은 상태
            if state and not (d / "done").exists():
                Tx.rollback_dir(self, d, state)
                restored.append(state["label"])
                self.log("recovery", f"중단된 작업을 되돌렸습니다: {state['label']}")
            shutil.rmtree(d, ignore_errors=True)
        return restored


class Tx:
    """메모리에 변경을 모았다가 한 번에 반영한다. 읽기는 아직 반영 전인 변경을 먼저 본다."""

    def __init__(self, ws: Workspace, label: str):
        self.ws, self.label, self.tz = ws, label, ws.tz
        self.changes: dict[str, str | None] = {}
        self.base: dict[str, str | None] = {}
        self.config = ws.config

    def _remember_base(self, rel):
        if rel not in self.base:
            p = self.ws.path(rel)
            self.base[rel] = sha(p.read_bytes()) if p.is_file() else None

    def read_text(self, rel: str) -> str | None:
        if rel in self.changes:
            return self.changes[rel]
        self._remember_base(rel)
        return self.ws.read_text(rel)

    def list(self, prefix: str, suffix: str = "") -> list[str]:
        prefix = prefix.rstrip("/") + "/"
        found = set(self.ws.list(prefix, suffix))
        for rel, text in self.changes.items():
            if rel.startswith(prefix) and rel.endswith(suffix):
                found.discard(rel) if text is None else found.add(rel)
        return sorted(found)

    def write(self, rel: str, text: str):
        self.ws.path(rel)
        self._remember_base(rel)
        if rel not in self.changes and self.ws.read_text(rel) == text:
            return
        self.changes[rel] = text

    def delete(self, rel: str):
        self._remember_base(rel)
        self.changes[rel] = None

    def commit(self):
        if not self.changes:
            return
        for rel in self.changes:
            p = self.ws.path(rel)
            current = sha(p.read_bytes()) if p.is_file() else None
            if current != self.base[rel]:
                raise ConcurrentEdit(f"처리하는 동안 파일이 바뀌었습니다: {rel}", "Obsidian 등에서 저장이 끝난 뒤 다시 시도하세요. 아무것도 반영되지 않았습니다.")
        d = self.ws.root / ".episteme" / "tx" / uuid.uuid4().hex
        items = []
        for i, (rel, text) in enumerate(sorted(self.changes.items())):
            p = self.ws.path(rel)
            existed = p.is_file()
            if existed:
                _fsync_write(d / f"{i}.old", p.read_bytes())
            if text is not None:
                _fsync_write(d / f"{i}.new", text.encode("utf-8"))
            items.append({"i": i, "rel": rel, "existed": existed, "delete": text is None})
        state = {"label": self.label, "items": items, "at": now_iso(self.tz)}
        _fsync_write(d / "journal.json", json.dumps(state, ensure_ascii=False).encode())
        try:
            for it in items:
                target = self.ws.path(it["rel"])
                if it["delete"]:
                    target.unlink(missing_ok=True)
                else:
                    _replace(d / f"{it['i']}.new", target)
        except Exception:
            self.rollback_dir(self.ws, d, state)
            shutil.rmtree(d, ignore_errors=True)
            raise
        _fsync_write(d / "done", b"1")
        shutil.rmtree(d, ignore_errors=True)

    @staticmethod
    def rollback_dir(ws: Workspace, d: Path, state: dict):
        for it in state["items"]:
            target = ws.path(it["rel"])
            old = d / f"{it['i']}.old"
            if it["existed"]:
                tmp = d / f"{it['i']}.restore"
                shutil.copyfile(old, tmp)
                _replace(tmp, target)
            else:
                target.unlink(missing_ok=True)
