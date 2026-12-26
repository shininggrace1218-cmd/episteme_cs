"""관리 서버의 요청 방어와 실제 HTTP 동작"""
import http.client
import json
import threading

import pytest
from conftest import raw

from episteme import admin_server
from episteme.state import State


@pytest.fixture
def srv(ws):
    s, token = admin_server.serve(ws, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]

    def req(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        h = {"X-Episteme-Token": token, "Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
        h.update({k.replace("_", "-"): v for k, v in headers.items()})
        h = {k: v for k, v in h.items() if v is not None}
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
        r = c.getresponse()
        data = r.read()
        return r.status, (json.loads(data) if "json" in r.getheader("Content-Type", "") else data), r
    req.port = port
    yield req
    s.shutdown()
    s.server_close()


def test_bound_to_loopback_only(ws):
    s, _ = admin_server.serve(ws, 0)
    assert s.server_address[0] == "127.0.0.1"
    s.server_close()


def test_rejects_cross_site_and_rebinding(srv):
    assert srv("GET", "/api/status")[0] == 200
    for h in ({"Origin": "https://evil.example"}, {"Origin": None}, {"X_Episteme_Token": "x"}, {"X_Episteme_Token": None}, {"Host": "evil.example"}, {"Sec_Fetch_Site": "cross-site"}, {"Content_Type": "text/plain"}):
        assert srv("POST", "/api/backup", {}, **h)[0] in (403, 415), h
    assert srv("GET", "/", Host="attacker.test")[0] == 403
    assert srv("GET", "/api/status", X_Episteme_Token=None)[0] == 403


@pytest.mark.parametrize("path", ["/ui/../pyproject.toml", "/ui/%2e%2e/pyproject.toml", "/assets/..%2f..%2fpyproject.toml", "/exports/../episteme.workspace.json", "/ui/..%5c..%5cpyproject.toml", "/preview/../../ledger/packages.jsonl"])
def test_static_traversal(srv, path):
    s, d, _ = srv("GET", path)
    assert s in (403, 404) and b"[project]" not in (d if isinstance(d, bytes) else b"")


@pytest.mark.parametrize("f", ["../x.md", "episteme.workspace.json", "ledger/evidence.jsonl", "vault/../ledger/x.md", "/etc/passwd"])
def test_note_api_traversal(srv, f):
    from urllib.parse import quote
    assert srv("GET", "/api/note?file=" + quote(f, safe=""))[0] == 400
    assert srv("POST", "/api/note-save", {"file": f, "text": "x", "hash": "x"})[0] == 400


def test_headers_and_unknown_routes(srv):
    _, _, r = srv("GET", "/")
    assert "script-src 'self'" in r.getheader("Content-Security-Policy") and r.getheader("X-Content-Type-Options") == "nosniff"
    assert srv("POST", "/api/__class__", {})[0] == 404 and srv("GET", "/api/_html")[0] == 404


def test_import_edit_and_conflict_over_http(srv, ws):
    s, p, _ = srv("POST", "/api/import-preview", {"text": raw("2-explain")})
    assert s == 200 and p["status"] == "ready" and any(c["kind"] == "assessment" and c["after"]["level"] == "L2" for c in p["changes"])
    assert not State(ws).events, "미리보기는 저장하지 않는다"
    assert srv("POST", "/api/import-apply", {"text": raw("2-explain"), "token": p["token"]})[1]["status"] == "applied"
    rel = State(ws).notes["c-sql"].rel
    from urllib.parse import quote
    n = srv("GET", "/api/note?file=" + quote(rel))[1]
    ok = srv("POST", "/api/note-save", {"file": rel, "text": n["text"].replace("## 나의 메모\n\n_아직 기록이 없습니다._", "## 나의 메모\n\n메모"), "hash": n["hash"]})[1]
    assert ok["status"] == "saved"
    assert srv("POST", "/api/note-save", {"file": rel, "text": n["text"], "hash": n["hash"]})[1]["status"] == "conflict"
    bad = srv("POST", "/api/note-save", {"file": rel, "text": "---\ntitle: [깨짐\n---\n", "hash": ok["hash"]})
    assert bad[0] == 400 and "번째 줄" in bad[1]["error"] and State(ws).notes["c-sql"].section("my_notes") == "메모"


def test_publish_without_consent_is_refused(srv):
    p = srv("GET", "/api/plan")[1]
    assert srv("POST", "/api/publish", {"token": p["token"]})[0] == 400
    assert srv("POST", "/api/push", {})[0] == 400
    assert srv("POST", "/api/approve", {"items": [{"kind": "concept", "item_id": "c-sql"}]})[0] == 400
