# 구조

```text
ChatGPT 프로젝트 ──(JSON 패키지, 사용자가 옮김)──▶ 관리 화면 / CLI
       ▲                                              │
       └──(컨텍스트 파일, 사용자가 옮김)──────────────┤
                                                      ▼
                                          Core (core/episteme)
                                          검증 · 계산 · 트랜잭션
                                                      │
                    비공개 작업공간 (저장소 밖) ◀─────┤
                    vault · ledger · approvals …      │ 승인된 스냅샷만
                                                      ▼
                            공개 저장소: public-content / public-data
                                                      │ push (사용자 승인)
                                                      ▼
                                    GitHub Actions ▶ GitHub Pages
```

## 모듈 (`core/episteme/`)

| 파일 | 책임 |
|---|---|
| `workspace.py` | 경로 경계, 잠금, 원자적 트랜잭션, 장애 복구 |
| `ledger.py` | 추가 전용 JSONL, 줄마다 이어지는 해시 |
| `notes.py` | Markdown 노트의 속성, 구역, 자동 블록 |
| `state.py` | 전체 상태 읽기, 이름 찾기, 관계, 버전 해시 |
| `mastery.py` | 이해도, 신뢰도, 단계 계산 |
| `growth.py`, `review.py` | 성장 지표, 복습 우선순위 |
| `package.py` | 패키지 검증, 대조, 미리보기, 반영, 격리 |
| `vault.py` | Obsidian 편집 흡수, 파생 화면 재생성, 이름 바꾸기 |
| `context.py` | 크기 제한 컨텍스트 |
| `publish.py`, `scan.py` | 승인, 공개 자료 생성, 유출 검사, Git |
| `sitegen.py`, `render.py` | 정적 사이트, 안전한 Markdown |
| `export.py`, `backup.py`, `validate.py`, `actions.py` | 출력, 백업, 점검, 편집 동작 |
| `cli.py`, `admin_server.py`, `mcp_server.py` | 같은 Core를 쓰는 세 가지 입구 |

`admin/`은 관리 화면, `site/`는 사이트 템플릿과 정적 파일이다. 색과 글꼴 토큰(`site/static/tokens.css`)을 함께 쓴다.

## 무엇이 원본인가

| 자료 | 원본 | 고치는 방법 |
|---|---|---|
| 개념 본문, 성장 글 | `vault/`의 Markdown | Obsidian, 관리 화면, 승인한 패키지 |
| 사건, 근거, 평가, 관계, 질문, 프로필 | `ledger/*.jsonl` | 추가만 한다. 정정도 새 줄이다 |
| 공개 승인과 스냅샷 | `approvals/approvals.jsonl` | 승인 또는 취소 기록 추가 |
| 상태표, MOC, Canvas, 학습 기록, 복습 목록 | 없음(파생) | `rebuild`가 다시 만든다 |
| `public-content/`, `public-data/` | 없음(파생) | `publish`가 다시 만든다 |

노트 안에서도 소유자를 나눈다. AI가 마지막으로 쓴 구역의 해시를 `.episteme/notes_state.json`에 두고, 현재 내용과 다르면 사용자의 글로 본다. 사용자의 글과 AI 제안이 부딪히면 유지, 교체, 덧붙이기 가운데 고르게 하고 기본값은 유지다. `<!-- episteme:auto … -->` 블록은 자동 생성물이며, 직접 고친 흔적이 있으면 덮어쓰지 않고 알린다.

## 트랜잭션

1. 변경을 메모리에 모은다. 읽기는 모인 변경을 먼저 본다.
2. 반영 직전에 처음 읽은 파일이 그대로인지 확인한다. 바뀌었으면 전체를 취소한다.
3. 이전 파일과 새 파일, 작업 목록을 `.episteme/tx/`에 먼저 저장한다.
4. 파일을 하나씩 교체한다. 오류가 나면 이전 파일로 되돌린다.
5. 전원이 꺼진 경우 다음에 열 때 목록을 보고 되돌린다.

미리보기는 같은 코드를 실행하고 4번만 하지 않는다. 그래서 미리 본 결과와 실제 결과가 같다. 미리보기 뒤 자료가 바뀌면 토큰이 달라져 반영을 거절한다.
