# 시험 결과

2026-12-27 기준. 실제로 실행한 결과만 적는다. 시험 자료는 모두 `synthetic`으로 표시한 가상 시나리오다.

## 실행 환경과 결과

| 환경 | 명령 | 결과 |
|---|---|---|
| 개발 환경 Linux, Python 3.13, Chromium 159 | `python -m pytest -q` | 140 통과 |
| GitHub Actions `ubuntu-latest`, Python 3.12 | 전체 시험, 사이트 빌드 | 138 통과, 1 건너뜀(MCP 미설치) |
| GitHub Actions `windows-latest`, Python 3.15 | `setup.cmd` → `scripts/smoke.ps1` → 브라우저를 뺀 시험 | 125 통과, 2 건너뜀(MCP 미설치, 시험용 Chrome 경로 없음) |

Windows에서는 사용자가 쓰는 `setup.cmd`와 `start.ps1`을 Windows PowerShell로 그대로 실행했다. 한글과 공백이 든 경로에서 초기화, 반영 4번, 점검, 컨텍스트, 교과서 PDF(Edge/Chrome), 백업, 관리 화면 접속까지 확인했다.

## 요구 항목별

| 영역 | 확인한 것 | 시험 |
|---|---|---|
| 설치 | 새 폴더에서 잠금 파일로 설치, 초기화, 실행 | CI windows, 로컬 `setup.sh` |
| 데이터 | 스키마, 한국어, ID·별칭·참조, 관계 방향, 미확인 null | `test_import.py`, `test_publish.py` |
| 학습 반영 | 파일과 붙여넣기 → 미리보기 → 반영 → 노트·사건·지도·일기 | `test_whole_journey_in_admin` |
| 이해도 | 상승, 하락, 미확인, 부분 평가, 반복, AI 지원 상한, 정정, 늦은 도착, rubric 변경, 시간 경과, 과거 시점 | `test_mastery.py` 22개 |
| 중복·충돌 | 재수입 무효, 겹친 내용, 낡은 기준, 직접 고친 글 보존, 잘못된 JSON 격리 | `test_import.py` |
| 트랜잭션 | 쓰는 도중 오류와 강제 종료를 주입해 원래대로 돌아오는지, 백업과 복원 | `test_failure_midway…`, `test_crash_is_recovered…`, `test_backup_and_restore` |
| 편집 | Obsidian 형식의 파일 수정(Windows 줄바꿈 포함) → 재생성 → 보존 | `test_obsidian_round_trip` 등 |
| 공개 경계 | 승인하지 않은 ID, 원문, 메모, 경로가 공개 자료, HTML, 검색 색인, PDF, Git 커밋에 없는지. 일부러 섞었을 때 검사기가 막는지 | `test_publish.py` |
| 보안 | 경로 탈출, 위험한 HTML, 다른 사이트의 요청, DNS rebinding, 승인 없는 공개 | `test_admin.py`, `test_publish.py` |
| 사이트 | 링크, 하위 경로와 root, 지도 필터·클릭·키보드·표, 검색, 분석, 타임라인, 빈 상태, 연결 오류 안내 | `test_browser.py` |
| 화면 | 390px과 1280px, 밝은·어두운 화면에서 14개 페이지: 넘침, 오류, 이름 없는 버튼. 네 페이지의 글자 대비 | `test_every_page_fits…`, `test_text_contrast` |
| AI 데이터 | JSON·JSONL, 스키마, checksum, 주소, JSON-LD, sitemap, RSS, llms.txt | `test_machine_readable_outputs` |
| 계산 일치 | 웹의 지표와 Core의 지표가 세 시점에서 같은지 | `test_browser_metrics_match_python` |
| 인쇄 | 실제 PDF의 A4 크기, 한글 추출, 공개 범위 | `test_print_pdf…`, `test_public_pdf…` |
| MCP | 공식 SDK 클라이언트로 stdio 서버 호출, 쓰기 제한 | `test_mcp.py`(로컬에서만) |

## 핵심 시나리오의 실제 값

가상 사용자의 `인덱싱` 개념:

| 단계 | 결과 |
|---|---|
| 질문하고 설명을 받음 | U, 점수 없음 |
| 스스로 설명 | L2, 71.4 |
| 복습에서 오개념 발견 | L1, 48.8 |
| 교정하고 다시 확인 | L2, 73.8 |

## 성능 (합성 노드 2,000개, 개발 환경 CPU 2개)

`python scripts/benchmark.py 2000`으로 잰 값(초).

| 작업 | 시간 |
|---|---|
| 파생 화면 전체 재생성 | 1.9 |
| 패키지 미리보기 / 반영(평가 300건) | 2.3 / 5.3 |
| 공개 자료 계산 / 쓰기 | 1.9 / 3.6 |
| 사이트 빌드 | 2.0 |
| 지도 첫 표시(관계 많은 300개부터) | 0.6 |
| 검색 | 0.03 |

## 찾아서 고친 문제

- 선수 지식 트리가 관계가 많을 때 페이지 크기가 폭발적으로 커졌다. 같은 개념을 한 번만 펼치게 고쳤다(2,000개 빌드 17.6초 → 2.0초).
- 공개 확인 토큰에 생성 시각이 들어 있어 1초만 지나도 승인이 거절되었다. 내용만으로 계산하게 고쳤다.
- `모두 선택`에 프로필이 섞여 승인 전체가 실패했다. 프로필은 항목을 직접 고를 때만 선택되게 했다.
- 신뢰도 슬라이더의 이름을 화면 낭독기가 읽지 못했다.

## 확인하지 못한 것

| 항목 | 이유 | 확인 방법 |
|---|---|---|
| 실제 ChatGPT에서 지침과 JSON 생성 | 사용자의 계정이 필요하다 | `06_CHATGPT_SETUP.md` 4번과 첫 학습 반영 |
| Obsidian 앱에서 여는 모습 | 앱을 실행할 수 없는 환경이다. 파일 형식은 공식 문서에 맞췄다 | `vault` 폴더를 열어 START_HERE, Canvas, 그래프 색, Bases 확인 |
| 실제 스마트폰과 화면 낭독기 | 크기와 터치를 흉내 낸 브라우저로만 확인했다 | 배포 후 휴대폰에서 지도 조작 |
| VS Code·Claude Code에서 MCP 연결 | 프로토콜 수준에서만 확인했다 | `13_FUTURE_INTEGRATIONS.md` |
| 종이 인쇄 | PDF까지만 확인했다 | 한 장 시험 인쇄 |
| GitHub Pages 배포 | [STATUS.md](STATUS.md) 참고 | |
