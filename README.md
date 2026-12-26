# EPISTEME

*A mind in the making.*

ChatGPT와 공부한 내용을 내 컴퓨터에 기록하고, 이해가 어떻게 바뀌는지 근거와 함께 보여 주며, 승인한 것만 웹사이트로 공개하는 개인 지식·학습 시스템입니다.

- **비공개가 기본입니다.** 원본은 저장소 밖의 폴더에 있고, 하나씩 승인한 내용만 이 저장소에 들어옵니다.
- **점수는 오르기도 내리기도 합니다.** 질문했거나 설명을 읽은 것만으로는 오르지 않습니다. 확인하지 않은 것은 0점이 아니라 미확인입니다.
- **내가 고친 글은 지켜집니다.** AI가 덮어쓰지 않고 물어봅니다.
- **추가 비용이 없습니다.** 유료 AI API, 서버, 데이터베이스를 쓰지 않습니다.

## 시작하기 (Windows)

Python 3.11 이상을 설치한 뒤:

```powershell
git clone https://github.com/shininggrace1218-cmd/episteme_cs.git
cd episteme_cs
.\setup.cmd
.\start.cmd
```

자세한 순서는 **[docs/00_START_HERE.md](docs/00_START_HERE.md)** 에 있습니다. macOS와 Linux에서는 `./setup.sh`, `./start.sh`를 씁니다.

## 매일

1. ChatGPT의 `EPISTEME — Learning` 프로젝트에서 공부합니다. ([설정 방법](docs/06_CHATGPT_SETUP.md))
2. `오늘 학습 반영해 줘`라고 말해 JSON을 받습니다.
3. 관리 화면의 **학습 반영**에 넣고, 바뀔 내용을 확인한 뒤 반영합니다.
4. 가끔 **컨텍스트**를 새로 만들어 ChatGPT에 전달하고, **공개**에서 보여 줄 것을 고릅니다.

## 문서

| 쓰는 사람 | 만드는 사람과 AI |
|---|---|
| [학습 흐름](docs/05_LEARNING_WORKFLOW.md) | [작업 규칙](AGENTS.md) |
| [Obsidian](docs/07_OBSIDIAN_GUIDE.md) | [지금 상태](docs/STATUS.md) |
| [웹사이트 올리기](docs/08_GITHUB_PAGES_DEPLOY.md) | [구조](docs/02_ARCHITECTURE.md) |
| [고치기와 공개](docs/09_EDIT_AND_PUBLISH.md) | [데이터 정의](docs/03_DATA_SCHEMA.md) |
| [출력](docs/10_EXPORT_AND_PRINT.md) | [평가 방법](docs/04_ASSESSMENT_METHOD.md) |
| [보안](docs/11_SECURITY_PRIVACY.md) | [결정과 이유](docs/DECISIONS.md) |
| [문제 해결](docs/12_TROUBLESHOOTING.md) | [시험 결과](docs/TEST_REPORT.md) |

## 명령

`.\.venv\Scripts\python -m episteme` 다음에 씁니다. 각 명령에 `--help`를 붙이면 설명이 나옵니다.

`init` 작업공간 만들기 · `import` 반영 · `context` 컨텍스트 · `review` 복습 · `rebuild` Obsidian 편집 반영 · `publish` 공개 · `export` 출력 · `report` 기간 보고서 · `backup` / `restore` · `validate` 점검 · `site` 사이트 빌드 · `admin` 관리 화면 · `mcp` MCP 서버 · `config` 설정

## 라이선스

코드는 [MIT](LICENSE), 콘텐츠와 데이터(`public-content/`, `public-data/`, `core/episteme/seed/`)는 CC BY-NC-ND 4.0입니다. 이해도 값은 AI 추정이며 공인 자격이 아닙니다.
