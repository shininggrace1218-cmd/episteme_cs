"""공식 SDK 클라이언트로 stdio 서버를 실제로 띄워 호출한다."""
import asyncio
import json
import sys

import pytest
from conftest import raw

pytest.importorskip("mcp")


def call(ws, steps, write=False):
    from mcp import ClientSession, StdioServerParameters, stdio_client

    async def go():
        args = ["-m", "episteme", "mcp", "--workspace", str(ws.root)] + (["--allow-write"] if write else [])
        async with stdio_client(StdioServerParameters(command=sys.executable, args=args)) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = [t.name for t in (await s.list_tools()).tools]
                return names, [await s.call_tool(n, a) for n, a in steps(names)]
    return asyncio.run(go())


def text(result):
    return "\n".join(c.text for c in result.content)


def test_read_tools(learned):
    names, (ctx, concept, hist) = call(learned, lambda _: [("get_context", {"query": "인덱스"}), ("get_concept", {"name_or_id": "인덱싱"}), ("get_assessment_history", {"name_or_id": "c-indexing"})])
    assert "apply_approved_updates" not in names and not any("publish" in n or "push" in n for n in names)
    assert "base_revision" in text(ctx) and '"L2"' in text(concept) and "2026-01-20" in text(hist)


def test_write_needs_flag_and_approval(ws):
    from episteme.package import preview
    from episteme.state import State
    token = preview(ws, raw("2-explain"))["token"]
    arg = {"package_json": raw("2-explain"), "token": token}
    _, (no, yes) = call(ws, lambda _: [("apply_approved_updates", {**arg, "user_approved": False}), ("apply_approved_updates", {**arg, "user_approved": True})], write=True)
    assert json.loads(text(no))["status"] == "refused" and json.loads(text(yes))["status"] == "applied"
    assert State(ws).summary("c-indexing")["level"] == "L2"
