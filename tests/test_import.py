"""학습 반영: 정상·중복·충돌·격리·트랜잭션·편집 보존"""
import json

import pytest
from conftest import STEPS, edited, raw

from episteme import actions, backup, ledger, package, vault, workspace
from episteme.notes import Note
from episteme.state import State
from episteme.util import EpistemeError, end_of_day, sha

C = "c-indexing"


def snapshot(ws):
    return {r: sha(ws.path(r).read_bytes()) for r in ws.list(".") if not r.startswith(("logs/", "backups/", "inbox/", ".episteme/"))}


def test_full_scenario(ws):
    seen = []
    for s in STEPS:
        pre = package.preview(ws, raw(s))
        assert pre["status"] == "ready", pre["errors"]
        r = package.apply(ws, raw(s), pre["token"])
        assert r["status"] == "applied"
        seen.append(State(ws).summary(C))
    assert seen[0]["level"] == "U" and seen[0]["score"] is None, "설명을 받은 것만으로 승급하지 않는다"
    assert seen[1]["level"] == "L2" and seen[1]["score"] == 71.4
    assert seen[2]["score"] < seen[1]["score"] and seen[2]["level"] == "L1"
    assert seen[3]["score"] > seen[2]["score"] and seen[3]["level"] == "L2"
    st = State(ws)
    note = st.notes[C]
    assert "쓰기가 느려진다" in note.section("misconceptions")
    assert note.meta["tags"][0] == "state/understood"
    assert "c-b-tree" in st.notes and any(e["relation_type"] == "uses" for e in st.edges_of("c-b-tree"))
    log = ws.read_text("vault/03_LEARNING_LOG/2026-01-20.md")
    assert "오개념 발견" in log
    assert any("인덱스의 이면을 보다" in r for r in ws.list("vault/06_GROWTH_CHRONICLE"))
    assert st.questions[next(iter(st.questions))]["status"] == "resolved"
    assert st.summary(C, as_of=end_of_day("2026-01-10"))["score"] == 71.4, "과거 날짜 상태 복원"


def test_reimport_is_noop(learned):
    before = snapshot(learned)
    for s in STEPS:
        assert package.apply(learned, raw(s))["status"] == "duplicate"
    renamed = edited("2-explain", package_id="pkg-other-name", created_at="2026-02-02")
    assert package.apply(learned, renamed)["status"] == "duplicate", "이름만 바꾼 같은 내용"
    assert snapshot(learned) == before


def test_same_id_different_content_rejected(learned):
    r = package.apply(learned, edited("2-explain", uncertainties=["새 내용"]))
    assert r["status"] == "invalid" and "package_id" in r["errors"][0]["message"]


def test_overlapping_package_does_not_double_count(learned):
    n = len(State(learned).events)
    p = json.loads(raw("2-explain"))
    p["package_id"], p["uncertainties"] = "pkg-overlap-1", ["겹치는 패키지"]
    r = package.apply(learned, json.dumps(p))
    assert r["status"] == "applied" and len(State(learned).events) == n
    assert len(State(learned).summary(C)["points"]) == 3


def test_paste_with_surrounding_text(ws):
    text = "정리했습니다!\n\n```json\n" + raw("1-question") + "\n```\n\n다운로드해서 쓰세요."
    assert package.preview(ws, text)["status"] == "ready"


@pytest.mark.parametrize("text", ["안녕하세요", '{"schema_version": "1.0"', "[1,2]", '{"schema_version":"1.0","schema_version":"1.0"}', '{"a": NaN}'])
def test_malformed_is_quarantined_and_nothing_changes(ws, text):
    before = snapshot(ws)
    r = package.apply(ws, text)
    assert r["status"] == "invalid" and r["repair_prompt"]
    assert snapshot(ws) == before
    assert any(f.endswith(".txt") for f in ws.list("inbox/quarantine"))


def bad(step, fn):
    p = json.loads(raw(step))
    fn(p)
    return json.dumps(p, ensure_ascii=False)


@pytest.mark.parametrize("fn,word", [
    (lambda p: p["assessments"][0].update(evidence_refs=[]), "근거"),
    (lambda p: p["assessments"][0]["dimensions"].update(limits={"score": 0}), "0점"),
    (lambda p: p["assessments"][0]["dimensions"]["mechanism"].update(score=140), "범위"),
    (lambda p: p["assessments"][0].update(concept_ref="없는개념"), "찾을 수 없습니다"),
    (lambda p: p["learning_events"][0].update(event_type="got_smarter"), "허용되지"),
    (lambda p: p["learning_events"][0].update(occurred_at="2026-02-31"), "없는 날짜"),
    (lambda p: p["learning_events"][0].update(occurred_at="2999-01-01"), "미래"),
    (lambda p: p["assessments"][0].update(rubric_version="v9"), "rubric"),
    (lambda p: p["assessments"][0].update(supersedes="a-000000000000"), "정정할 평가"),
])
def test_semantic_errors(ws, fn, word):
    r = package.preview(ws, bad("2-explain", fn))
    assert r["status"] == "invalid" and any(word in e["message"] for e in r["errors"]), r["errors"]


def test_unknown_fields_warn_only(ws):
    r = package.preview(ws, bad("2-explain", lambda p: p.update(iq_score=150)))
    assert r["status"] == "ready" and any("iq_score" in w["message"] for w in r["warnings"])


def test_user_edit_survives_ai_update(ws):
    n = State(ws).notes[C]
    got = actions.read_note(ws, n.rel)
    mine = got["text"].replace("책 뒤의 찾아보기와 같다.", "내가 직접 쓴 예시다.")
    assert actions.save_note(ws, n.rel, mine, got["hash"])["status"] == "saved"
    p = json.dumps({"schema_version": "1.0", "package_id": "pkg-edit-1", "created_at": "2026-01-02", "concepts": [{"ref": "x", "concept_id": C, "title": "인덱싱", "sections": {"example": "AI가 새로 쓴 예시", "why": "AI가 새로 쓴 이유"}}]})
    pre = package.preview(ws, p)
    d = pre["decisions"][0]
    assert d["id"] == f"section:{C}:example" and d["value"] == "keep" and "내가 직접" in d["before"]
    package.apply(ws, p)
    note = State(ws).notes[C]
    assert "내가 직접 쓴 예시다" in note.section("example") and note.section("why") == "AI가 새로 쓴 이유"
    assert actions.versions(ws, C)


def test_append_choice_keeps_both(ws):
    n = State(ws).notes[C]
    n.set_section("example", "내 예시")
    ws.path(n.rel).write_text(n.text(), encoding="utf-8")
    p = json.dumps({"schema_version": "1.0", "package_id": "pkg-edit-2", "created_at": "2026-01-02", "concepts": [{"ref": "x", "concept_id": C, "title": "인덱싱", "sections": {"example": "AI 예시"}}]})
    package.apply(ws, p, choices={f"section:{C}:example": "append"})
    note = State(ws).notes[C]
    assert note.section("example") == "내 예시\n\nAI 예시"
    assert vault.user_owned(State(ws), C, "example")


def test_stale_base_is_detected(ws):
    from episteme import context
    base = context.build(ws)["revision"]
    mk = lambda pid, t: json.dumps({"schema_version": "1.0", "package_id": pid, "created_at": "2026-01-02", "base_revision": base, "concepts": [{"ref": "x", "concept_id": C, "title": "인덱싱", "sections": {"why": t}}]})
    package.apply(ws, mk("pkg-stale-1", "첫 번째 변경"))
    d = package.preview(ws, mk("pkg-stale-2", "낡은 기준의 변경"))["decisions"]
    assert d and d[0]["reason"] == "stale" and d[0]["value"] == "keep"


def test_preview_token_guards_changes(ws):
    t = package.preview(ws, raw("2-explain"))["token"]
    n = State(ws).notes[C]
    n.set_section("why", "그 사이에 고침")
    ws.path(n.rel).write_text(n.text(), encoding="utf-8")
    with pytest.raises(EpistemeError, match="미리보기 이후"):
        package.apply(ws, raw("2-explain"), t)
    assert not State(ws).events


def test_similar_concept_offers_merge(ws):
    p = json.dumps({"schema_version": "1.0", "package_id": "pkg-sim-1", "created_at": "2026-01-02", "concepts": [{"ref": "n", "title": "관계형 모델링", "sections": {"gaps": "x"}}]})
    d = package.preview(ws, p)["decisions"][0]
    assert d["id"] == "merge:n" and "c-relational-model" in [o["value"] for o in d["options"]]
    package.apply(ws, p, choices={"merge:n": "c-relational-model"})
    assert State(ws).notes["c-relational-model"].section("gaps") == "x"
    assert State(ws).resolve("관계형 모델링") == "c-relational-model"


def test_exclude_assessment(ws):
    package.apply(ws, raw("2-explain"), exclude=["assessment:0"])
    st = State(ws)
    assert st.events and st.summary(C)["level"] == "U"


def test_failure_midway_restores_everything(ws, monkeypatch):
    before, real, calls = snapshot(ws), workspace._replace, {"n": 0}

    def flaky(src, dst):
        if str(src).endswith(".new"):
            calls["n"] += 1
            if calls["n"] == 4:
                raise OSError("디스크 오류(주입)")
        return real(src, dst)

    monkeypatch.setattr(workspace, "_replace", flaky)
    with pytest.raises(OSError):
        package.apply(ws, raw("2-explain"))
    assert snapshot(ws) == before


def test_crash_is_recovered_on_next_open(ws, monkeypatch):
    before, real, calls = snapshot(ws), workspace._replace, {"n": 0}

    class PowerLoss(BaseException):
        pass

    def die(src, dst):
        if str(src).endswith(".new"):
            calls["n"] += 1
            if calls["n"] == 4:
                raise PowerLoss
        return real(src, dst)

    monkeypatch.setattr(workspace, "_replace", die)
    with pytest.raises(PowerLoss):
        package.apply(ws, raw("2-explain"))
    monkeypatch.undo()
    assert snapshot(ws) != before
    assert snapshot(workspace.Workspace(ws.root)) == before
    assert package.apply(ws, raw("2-explain"))["status"] == "applied"


def test_concurrent_edit_aborts(ws):
    n = State(ws).notes[C]
    with pytest.raises(workspace.ConcurrentEdit):
        with ws.transaction("t") as tx:
            tx.read_text(n.rel)
            ws.path(n.rel).write_text("다른 프로그램이 먼저 저장", encoding="utf-8")
            tx.write(n.rel, "내 변경")


def test_backup_and_restore(learned):
    name = backup.create(learned)
    before = snapshot(learned)
    n = State(learned).notes[C]
    learned.path(n.rel).write_text("망가뜨림", encoding="utf-8")
    learned.path("ledger/evidence.jsonl").unlink()
    d = backup.diff(learned, name)
    assert n.rel in d["changed"] and "ledger/evidence.jsonl" in d["added_back"]
    backup.restore(learned, name)
    assert snapshot(learned) == before


def test_ledger_tampering_detected(learned):
    from episteme.validate import check
    assert not [r for r in check(learned) if r["severity"] == "error"]
    p = learned.path("ledger/assessments.jsonl")
    p.write_text(p.read_text(encoding="utf-8").replace('"score":45', '"score":99'), encoding="utf-8")
    assert any("수정되었습니다" in r["message"] for r in check(learned))


def test_path_traversal_blocked(ws):
    for bad_path in ("../x", "/etc/passwd", "vault/../../x", "C:/x", "vault\\..\\..\\x"):
        with pytest.raises(EpistemeError):
            ws.path(bad_path)
    p = json.dumps({"schema_version": "1.0", "package_id": "../../evil", "created_at": "2026-01-01"})
    assert package.preview(ws, p)["status"] == "invalid"
    p = json.dumps({"schema_version": "1.0", "package_id": "pkg-path-1", "created_at": "2026-01-01", "concepts": [{"ref": "a", "title": "../../../탈출 $(rm -rf /)", "title_en": "../x"}]})
    assert package.apply(ws, p)["status"] == "applied"
    rel = State(ws).notes["c-x"].rel
    assert rel.startswith("vault/01_KNOWLEDGE/") and ".." not in rel.split("/")


def test_obsidian_round_trip(ws):
    st = State(ws)
    n = st.notes[C]
    text = ws.read_text(n.rel).replace("- '[[저장장치]]'\n", "- '[[저장장치]]'\n- \"[[데이터베이스]]\"\n").replace("## 나의 메모\n\n_아직 기록이 없습니다._", "## 나의 메모\n\n직접 쓴 메모 😀\n\n## 내가 만든 제목\n\n자유 형식")
    ws.path(n.rel).write_bytes(text.replace("\n", "\r\n").encode())  # Windows 줄바꿈
    ws.path("vault/01_KNOWLEDGE/데이터 시스템/해시 조인.md").write_text("내가 새로 만든 노트. [[인덱싱]]과 비교.\n", encoding="utf-8")
    with ws.transaction("r") as tx:
        info = vault.rebuild(tx)
    st = State(ws)
    assert "c-database" in st.prerequisites(C) and any("관계 추가" in m for m in info["messages"])
    assert "직접 쓴 메모 😀" in st.notes[C].body and "## 내가 만든 제목\n\n자유 형식" in st.notes[C].body
    new = st.resolve("해시 조인")
    assert new and st.notes[new].meta["domain"] == "data-systems" and "내가 새로 만든 노트" in st.notes[new].body
    ws.path(n.rel).write_text(ws.read_text(n.rel).replace("- '[[데이터베이스]]'\n", ""), encoding="utf-8")
    with ws.transaction("r") as tx:
        vault.rebuild(tx)
    assert "c-database" not in State(ws).prerequisites(C)
    once = snapshot(ws)
    with ws.transaction("r") as tx:
        vault.rebuild(tx)
    assert snapshot(ws) == once, "다시 만들어도 달라지지 않는다"


def test_broken_frontmatter_reports_line_and_blocks(ws):
    n = State(ws).notes[C]
    ws.path(n.rel).write_text(ws.read_text(n.rel).replace("title: 인덱싱", "title: 인덱싱: 이란: [열기"), encoding="utf-8")
    p = State(ws).problems[0]
    assert p["line"] == 4 and "큰따옴표" in p["hint"]
    with pytest.raises(EpistemeError):
        package.apply(ws, raw("1-question"))
    assert ledger.load(ws, "learning_events") == []


def test_auto_block_edit_is_not_overwritten(ws):
    n = State(ws).notes[C]
    ws.path(n.rel).write_text(ws.read_text(n.rel).replace("**연결**", "**연결** 내 손글씨"), encoding="utf-8")
    with ws.transaction("r") as tx:
        info = vault.rebuild(tx)
    assert info["auto_conflicts"] and "내 손글씨" in ws.read_text(n.rel)
    with ws.transaction("k") as tx:
        vault.resolve_auto_conflict(tx, n.rel, "status", "keep")
        vault.rebuild(tx)
    note = State(ws).notes[C]
    assert "내 손글씨" in note.section("my_notes") and not note.autos()["status"][1]


def test_rename_keeps_id_and_updates_links(learned):
    with learned.transaction("rename") as tx:
        rel = vault.rename_concept(tx, C, "데이터베이스 인덱스")
        vault.rebuild(tx)
    st = State(learned)
    assert st.notes[C].rel == rel and rel.endswith("데이터베이스 인덱스.md")
    assert "[[데이터베이스 인덱스]]" in st.notes["c-b-tree"].section("mechanism")
    assert st.resolve("인덱싱") == C and not st.broken_links() and st.summary(C)["points"]


def test_supersede_and_self_report(learned):
    last = State(learned).summary(C)["points"][-1]["assessment_id"]
    with pytest.raises(EpistemeError):
        actions.assessment_action(learned, last, "supersede")
    actions.assessment_action(learned, last, "supersede", "힌트가 많았음")
    st = State(learned)
    assert len(st.summary(C)["points"]) == 2 and any(a.get("assessment_id") == last for a in st.assessments)
    actions.self_report(learned, C, {"mechanism": 100, "recognition": 100}, "내 느낌")
    assert State(learned).summary(C)["score"] == st.summary(C)["score"]


def test_growth_report_never_invents(ws, learned):
    r = actions.growth_report(learned, "month", "2026-01")
    text = learned.read_text(r["file"])
    assert "평가 불가" in text and "오개념 발견" in text
    empty = actions.growth_report(learned, "month", "2025-03")
    assert "기록이 없어 평가할 수 없습니다" in learned.read_text(empty["file"])


def test_context_is_limited_and_relevant(learned):
    from episteme import context
    r = context.build(learned, "인덱스가 왜 빠른가요?", max_chars=9000)
    assert C in r["concepts"][:2] and r["chars"] <= 9000 and r["revision"] in r["text"]
    assert "c-indexing | 인덱싱 | L2" in context.build(learned)["text"]


def test_canvas_keeps_user_layout(ws):
    rel = "vault/00_HOME/데이터 시스템 지도.canvas"
    c = json.loads(ws.read_text(rel))
    c["nodes"][0]["x"] = -999
    c["nodes"].append({"id": "mine", "type": "text", "text": "내 카드", "x": 0, "y": 0, "width": 100, "height": 50})
    ws.path(rel).write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    with ws.transaction("r") as tx:
        vault.rebuild(tx)
    c2 = json.loads(ws.read_text(rel))
    assert next(n for n in c2["nodes"] if n["id"] == c["nodes"][0]["id"])["x"] == -999 and any(n["id"] == "mine" for n in c2["nodes"])


def test_note_parser_preserves_text_exactly():
    body = "머리말\n\n## 정의\n\n본문\n```\n## 코드 안 제목\n```\n\n## 모르는 제목\n내용"
    n = Note("x", {"id": "a"}, body)
    n.set_section("definition", n.section("definition"))
    assert "## 코드 안 제목" in n.section("definition") and Note.parse("x", n.text()).body == n.body
    n.set_section("why", "새 구역")
    assert n.body.index("## 존재 이유") > n.body.index("## 정의") and "## 모르는 제목\n내용" in n.body
