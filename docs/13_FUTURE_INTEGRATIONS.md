# 연동의 현재와 앞으로

## 지금 되는 것

| 연동 | 상태 |
|---|---|
| ChatGPT 프로젝트 | 파일과 붙여넣기로 옮긴다. 실제 ChatGPT 계정에서의 동작은 개발 중 시험하지 못했다 |
| 로컬 MCP 서버(stdio) | 구현했고 공식 Python SDK 클라이언트로 시험했다. VS Code나 Claude Code 화면에서의 연결은 시험하지 않았다 |
| GitHub Pages | 워크플로 제공. 배포 여부는 [STATUS.md](STATUS.md) |

### MCP 서버 켜기 (선택)

```powershell
.\.venv\Scripts\python -m pip install -e ".[mcp]"
```

Claude Code의 예:

```powershell
claude mcp add episteme -- "저장소경로\.venv\Scripts\python.exe" -m episteme mcp
```

도구: `get_context`, `get_concept`, `search_knowledge`, `get_assessment_history`, `get_review_queue`, `validate_package`, `preview_updates`. `--allow-write`를 붙이면 `apply_approved_updates`가 추가된다. 이 도구는 미리보기 토큰과 승인 표시가 모두 있어야 동작한다. 공개와 push 도구는 제공하지 않는다. 연결한 AI 서비스로 비공개 내용이 전달된다는 점에 유의한다.

## ChatGPT에서 직접 쓰기

OpenAI의 문서는 개발자 모드에서 원격 MCP 서버(SSE, streaming HTTP)를 연결하는 방법을 설명하지만, 쓰기 도구를 쓸 수 있는 요금제에 대한 안내가 문서마다 다르고 자주 바뀐다. 또 ChatGPT가 접속하려면 내 PC의 비공개 자료를 인터넷에서 닿을 수 있게 열어야 한다. 그래서 v1에서는 쓰지 않는다. 지원 범위가 확실해지고 인증을 갖춘 안전한 중계 방법이 있을 때 다시 검토한다. 그때도 `preview → 사용자 승인 → apply` 순서는 바꾸지 않는다.

비공식 화면 자동화, 세션 쿠키 수집은 앞으로도 하지 않는다.

## 역량·학습 기록 표준과의 대응 (초안)

아래는 **구현이 아니라 대응 관계 초안**이다. 서명과 발급 기관이 없으므로 이 자료를 검증 가능한 자격증명이라고 부르지 않는다.

| EPISTEME | Open Badges 3.0 / CLR 2.0 (1EdTech) | LER-RS (HR Open) | Schema.org |
|---|---|---|---|
| 역량 `competency` | `Achievement` | 역량·기술 항목 | `DefinedTerm`, `Person.knowsAbout` |
| 평가 `assessment` | `Result`, `ResultDescription` | 평가 결과 | 알맞은 형식 없음. 억지로 쓰지 않음 |
| 근거 `evidence` | `Evidence` | 근거 자료 | `CreativeWork` |
| 프로젝트 `project` | `Achievement` + `Evidence` | 경험 항목 | `CreativeWork` |
| 외부 인증 | `AchievementCredential`(발급 기관이 서명한 원본) | 자격 항목 | `EducationalOccupationalCredential` |

**한계**: Open Badges와 CLR의 최신 판은 W3C Verifiable Credentials 모델에 기대며 발급자의 신원과 서명이 핵심이다. EPISTEME의 평가는 AI 추정이고 발급 기관이 없으므로 내보내더라도 스스로 발급한 기록일 뿐이다. 외부 기관의 배지를 받으면 원본 링크를 근거(`external_certification`)로 연결하는 것이 맞다. 채용 시스템이 이 자료를 실제로 읽거나 유리하게 평가한다는 보장은 없다.

현재 사이트에 넣은 JSON-LD는 `WebSite`, `DefinedTerm`, `BlogPosting`, `Dataset`, `AboutPage`/`ProfilePage`이며 승인한 내용만 들어간다.

## 다음 후보

- 표준 형식 내보내기(위 대응표 검증 후)
- 발음이나 뜻이 비슷한 개념을 더 잘 찾는 중복 제안
- 수천 개 이상 개념에서의 부분 재생성
