"""Markdown 노트: frontmatter + 제목 구역(section) + 자동 블록. 건드리지 않은 부분은 글자 그대로 보존한다."""
from __future__ import annotations

import re
from datetime import date, datetime

import yaml

from .util import EpistemeError, sha

# 개념 노트의 표준 구역. personal=True는 공개 승인 화면에서 기본 해제, private=True는 절대 공개하지 않는다.
SECTIONS = [
    ("definition", "정의", {}),
    ("why", "존재 이유", {}),
    ("mechanism", "작동 원리", {}),
    ("example", "예시", {}),
    ("limits", "한계와 대안", {}),
    ("first_question", "나의 최초 질문", {"personal": True}),
    ("gaps", "지식 공백", {"personal": True}),
    ("misconceptions", "오개념과 교정", {"personal": True}),
    ("confirmed", "확인된 이해와 미검증 영역", {"personal": True}),
    ("checks", "검증 질문", {}),
    ("next_questions", "다음 질문", {"personal": True}),
    ("sources", "출처", {}),
    ("my_notes", "나의 메모", {"private": True}),
]
HEADING = {k: h for k, h, _ in SECTIONS}
KEY = {h: k for k, h, _ in SECTIONS}
PERSONAL = {k for k, _, o in SECTIONS if o.get("personal")}
PRIVATE = {k for k, _, o in SECTIONS if o.get("private")}
EMPTY = "_아직 기록이 없습니다._"

AUTO_RE = re.compile(r"<!-- episteme:auto:begin (?P<name>[\w-]+) sha=(?P<sha>\w+) -->\n(?P<body>.*?)<!-- episteme:auto:end (?P=name) -->", re.S)
LINK_RE = re.compile(r"(?<!!)\[\[([^\[\]|#]+)(#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")


class NoteError(EpistemeError):
    def __init__(self, rel, line, reason):
        super().__init__(f"{rel} {line}번째 줄: {reason}",
                         "노트 맨 위의 --- 와 --- 사이(속성)를 확인하세요. 값에 콜론(:)이나 따옴표가 있으면 전체를 큰따옴표로 감싸면 됩니다. "
                         "이전 내용은 관리 화면의 Editor > 과거 버전에서 복구할 수 있습니다.")
        self.rel, self.line = rel, line


_Base = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_Dumper = getattr(yaml, "CSafeDumper", yaml.SafeDumper)


class _Loader(_Base):
    pass


# 날짜를 문자열 그대로 유지한다(시간대·표기 손실 방지).
_Loader.yaml_implicit_resolvers = {
    k: [(t, r) for t, r in v if t != "tag:yaml.org,2002:timestamp"] for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _plain(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


class Note:
    def __init__(self, rel: str, meta: dict, body: str):
        self.rel, self.meta, self.body = rel, meta, body

    # ---- 읽고 쓰기 ----
    @classmethod
    def parse(cls, rel: str, text: str) -> "Note":
        text = text.replace("\r\n", "\n")
        if not text.startswith("---\n"):
            return cls(rel, {}, text)
        m = re.search(r"^---[ \t]*$", text[4:], re.M)
        if not m:
            raise NoteError(rel, 1, "속성 영역을 닫는 --- 가 없습니다.")
        raw = text[4:4 + m.start()]
        body = text[4 + m.end():]
        body = body[1:] if body.startswith("\n") else body
        try:
            meta = yaml.load(raw, Loader=_Loader)
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            raise NoteError(rel, (mark.line + 2) if mark else 1, f"속성 형식이 잘못되었습니다 ({getattr(e, 'problem', None) or '읽을 수 없음'}).") from None
        if meta is None:
            meta = {}
        if not isinstance(meta, dict):
            raise NoteError(rel, 2, "속성은 '이름: 값' 형식이어야 합니다.")
        return cls(rel, meta, body)

    def text(self) -> str:
        if not self.meta:
            return self.body
        head = yaml.dump({k: _plain(v) for k, v in self.meta.items()}, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000, default_flow_style=False)
        return f"---\n{head}---\n{self.body}"

    # ---- 구역 ----
    def _segments(self) -> list[list]:
        """[(제목 또는 None, 본문)] 목록. 코드 블록과 자동 블록 안의 ##은 제목으로 보지 않는다."""
        segs, cur, fence, auto = [[None, []]], None, None, False
        cur = segs[0]
        for line in self.body.split("\n"):
            f = re.match(r"\s*(```+|~~~+)", line)
            if f:
                mark = f.group(1)[0] * 3
                fence = None if fence == mark else (fence or mark)
            if line.startswith("<!-- episteme:auto:begin "):
                auto = True
            h = re.match(r"^## +(.+?)\s*$", line) if not fence and not auto else None
            if h:
                cur = [h.group(1), []]
                segs.append(cur)
            else:
                cur[1].append(line)
            if line.startswith("<!-- episteme:auto:end "):
                auto = False
        return segs

    @staticmethod
    def _join(segs) -> str:
        lines = []
        for h, body in segs:
            if h is not None:
                lines.append(f"## {h}")
            lines += body
        return "\n".join(lines)

    def sections(self) -> dict[str, str]:
        out = {}
        for h, body in self._segments():
            if h is not None:
                text = AUTO_RE.sub("", "\n".join(body)).strip()
                out[KEY.get(h, h)] = "" if text == EMPTY else text
        return out

    def section(self, key: str) -> str:
        return self.sections().get(key, "")

    def set_section(self, key: str, text: str):
        heading = HEADING.get(key, key)
        segs = self._segments()
        lines = ["", *(text.strip() or EMPTY).split("\n"), ""]
        for seg in segs:
            if seg[0] == heading:
                autos = [m.group(0) for m in AUTO_RE.finditer("\n".join(seg[1]))]
                seg[1] = lines + [x for a in autos for x in [*a.split("\n"), ""]]
                break
        else:
            order = [h for _, h, _ in SECTIONS]
            pos = len(segs)
            if heading in order:  # 표준 순서에 맞는 자리에 끼워 넣는다
                later = set(order[order.index(heading) + 1:])
                pos = next((i for i, s in enumerate(segs) if s[0] in later), len(segs))
            if pos and segs[pos - 1][1] and segs[pos - 1][1][-1] != "":
                segs[pos - 1][1].append("")
            segs.insert(pos, [heading, lines])
        self.body = self._join(segs)

    # ---- 자동 블록 ----
    def autos(self) -> dict[str, tuple[str, bool]]:
        """이름 -> (본문, 사용자가 손댔는지)"""
        return {m["name"]: (m["body"], sha(m["body"])[:16] != m["sha"]) for m in AUTO_RE.finditer(self.body)}

    def set_auto(self, name: str, content: str, heading: str | None = None, force=False) -> bool:
        """자동 블록 갱신. 사용자가 안을 고쳤다면 건드리지 않고 False를 돌려준다."""
        block = render_auto(name, content)
        for m in AUTO_RE.finditer(self.body):
            if m["name"] == name:
                if sha(m["body"])[:16] != m["sha"] and not force:
                    return False
                self.body = self.body[:m.start()] + block + self.body[m.end():]
                return True
        prefix = f"## {heading}\n\n" if heading else ""
        self.body = self.body.rstrip("\n") + ("\n\n" if self.body.strip() else "") + prefix + block + "\n"
        return True


def render_auto(name: str, content: str) -> str:
    body = content.strip("\n") + "\n"
    return f"<!-- episteme:auto:begin {name} sha={sha(body)[:16]} -->\n{body}<!-- episteme:auto:end {name} -->"


def strip_auto(text: str) -> str:
    return AUTO_RE.sub("", text)


def outside_code(text: str, fn) -> str:
    """코드 블록·인라인 코드 밖에만 fn을 적용한다."""
    parts = re.split(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", text, flags=re.S)
    return "".join(p if i % 2 else fn(p) for i, p in enumerate(parts))


def links(text: str) -> list[tuple[str, str | None]]:
    found = []
    outside_code(text, lambda t: found.extend((m.group(1).strip(), m.group(3)) for m in LINK_RE.finditer(t)) or t)
    return found
