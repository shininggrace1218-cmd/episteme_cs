"""백업과 복원. 모두 비공개 작업공간 안에만 저장한다."""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

from .util import EpistemeError, dump_json, now_iso, sha
from .workspace import CONFIG, Workspace

SKIP = ("backups/", ".episteme/tx/", ".episteme/lock", ".episteme/preview/", "exports/", "logs/")
KEEP_AUTO = 20


def _files(ws: Workspace):
    return [r for r in ws.list(".") if not r.startswith(SKIP) and "/.trash/" not in r]


def create(ws: Workspace, label: str = "manual") -> str:
    label = re.sub(r"[^a-z0-9-]", "", label.lower()) or "manual"
    stamp = re.sub(r"\D", "", now_iso(ws.tz)[:19])
    files = {r: ws.path(r).read_bytes() for r in _files(ws)}
    manifest = {"created_at": now_iso(ws.tz), "label": label, "schema_version": ws.config["schema_version"], "files": {r: sha(b) for r, b in files.items()}}
    name = f"{stamp}-{label}-{sha(manifest['files'])[:6]}.zip"
    tmp = ws.path(f"backups/{name}.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", dump_json(manifest))
        for r, b in files.items():
            z.writestr("data/" + r, b)
    tmp.replace(ws.path(f"backups/{name}"))
    if label.startswith("auto"):
        old = sorted(p for p in ws.path("backups").glob("*-auto-*.zip"))
        for p in old[:-KEEP_AUTO]:
            p.unlink()
    return name


def listing(ws: Workspace) -> list[dict]:
    out = []
    for p in sorted(ws.path("backups").glob("*.zip"), reverse=True):
        s = p.name
        out.append({"name": s, "at": f"{s[:4]}-{s[4:6]}-{s[6:8]} {s[8:10]}:{s[10:12]}", "label": s[15:-11], "size": p.stat().st_size})
    return out


def _open(ws: Workspace, name: str):
    if not re.fullmatch(r"[\w.-]+\.zip", name):
        raise EpistemeError("백업 이름이 올바르지 않습니다.")
    path: Path = ws.path(f"backups/{name}")
    if not path.is_file():
        raise EpistemeError(f"백업을 찾을 수 없습니다: {name}")
    z = zipfile.ZipFile(io.BytesIO(path.read_bytes()))
    manifest = json.loads(z.read("manifest.json"))
    files = {}
    for rel, digest in manifest["files"].items():
        ws.path(rel)  # 경로 검사
        data = z.read("data/" + rel)
        if sha(data) != digest:
            raise EpistemeError(f"백업 파일이 손상되었습니다: {rel}", "다른 백업을 선택하세요.")
        files[rel] = data
    if int(str(manifest["schema_version"]).split(".")[0]) > int(str(ws.config["schema_version"]).split(".")[0]):
        raise EpistemeError("더 새로운 버전에서 만든 백업이라 복원할 수 없습니다.")
    return manifest, files


def diff(ws: Workspace, name: str) -> dict:
    manifest, files = _open(ws, name)
    now = {r: sha(ws.path(r).read_bytes()) for r in _files(ws)}
    then = manifest["files"]
    return {"name": name, "created_at": manifest["created_at"], "added_back": sorted(set(then) - set(now)), "removed": sorted(set(now) - set(then)),
            "changed": sorted(r for r in set(now) & set(then) if now[r] != then[r])}


def restore(ws: Workspace, name: str) -> dict:
    """복원 전에 현재 상태를 자동으로 백업한 뒤, 트랜잭션으로 되돌린다."""
    d = diff(ws, name)
    _, files = _open(ws, name)
    safety = create(ws, "before-restore")
    with ws.transaction(f"restore {name}") as tx:
        for r in d["removed"]:
            tx.delete(r)
        for r in d["added_back"] + d["changed"]:
            tx.write(r, files[r].decode("utf-8")) if _is_text(files[r]) else _binary(tx, r, files[r])
    if CONFIG in d["changed"]:
        ws.config = json.loads(ws.path(CONFIG).read_text(encoding="utf-8"))
    ws.log("restore", f"백업에서 복원했습니다: {name}", safety=safety)
    return {**d, "safety_backup": safety}


def _is_text(b: bytes) -> bool:
    try:
        b.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _binary(tx, rel, data):  # 이미지 등 첨부 파일은 그대로 쓴다
    p = tx.ws.path(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
