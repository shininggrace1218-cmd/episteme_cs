# 문제가 생겼을 때

먼저 관리 화면의 `전체 점검`이나 `.\.venv\Scripts\python -m episteme validate`를 실행해 보세요. 어디가 문제인지와 고치는 방법이 나옵니다.

## 설치와 실행

| 증상 | 해결 |
|---|---|
| `Python 3.11 이상이 필요합니다` | python.org에서 설치하고 `Add python.exe to PATH`를 켭니다. 새 PowerShell 창에서 다시 실행합니다 |
| `이 시스템에서 스크립트를 실행할 수 없습니다` | `.ps1` 대신 `setup.cmd`, `start.cmd`를 실행합니다. 이번 실행에만 허용하며 시스템 설정은 바꾸지 않습니다 |
| 패키지 설치가 실패한다 | 인터넷 연결을 확인합니다. 회사망이 막는 경우 우회하지 말고 집에서 설치합니다 |
| 브라우저가 열리지 않는다 | 실행 창에 나온 주소를 직접 엽니다 |
| `관리 화면이 다시 시작되었습니다` | 페이지를 새로 고칩니다 |
| 포트가 사용 중이다 | 자동으로 다음 번호를 씁니다. `start.cmd -Port 9000`으로 정할 수도 있습니다 |

## 기록

| 증상 | 해결 |
|---|---|
| `고쳐야 할 노트가 있습니다` | 안내된 줄의 속성을 고칩니다. 값에 `:`가 있으면 전체를 큰따옴표로 감쌉니다. 글 편집에서 과거 버전을 불러올 수도 있습니다 |
| `처리하는 동안 파일이 바뀌었습니다` | Obsidian 저장이 끝난 뒤 다시 합니다. 아무것도 반영되지 않았습니다 |
| `미리보기 이후 노트나 기록이 바뀌었습니다` | `바뀔 내용 확인`을 다시 누릅니다 |
| `다른 작업이 진행 중입니다` | 잠시 기다립니다. 비정상 종료 뒤라면 10분 뒤 자동으로 풀립니다 |
| `기록 이후 수정되었습니다` | 원장 파일을 직접 고친 흔적입니다. 백업에서 복원합니다 |
| 작업 중 전원이 꺼졌다 | 다음에 열면 중단된 변경을 자동으로 되돌립니다. 패키지를 다시 넣으면 됩니다 |

## 되돌리기

관리 화면 > 백업에서 시점을 고르면 바뀌는 파일 목록을 먼저 보여 줍니다. 복원하기 직전 상태도 자동으로 백업합니다.

```text
backup                  지금 백업
backup --list           목록
restore --dry-run 이름  바뀌는 내용만 보기
restore 이름            복원
```

자동 백업은 최근 20개를 남기고, 직접 만든 백업은 지우지 않습니다.

**PC를 바꿀 때**: 작업공간 폴더를 통째로 복사하고 새 PC에서 설치한 뒤, 저장소 폴더의 `.local\workspace.json`에 새 위치를 적거나 명령에 `--workspace "새 위치"`를 붙입니다. `config --public-repo "저장소 위치"`도 한 번 실행합니다.

## 웹사이트

| 증상 | 해결 |
|---|---|
| 올렸는데 그대로다 | GitHub `Actions` 탭의 결과를 확인하고, 브라우저를 강력 새로고침(Ctrl+F5)합니다 |
| 지도가 비어 있다 | 필터 초기화를 누릅니다. 연결 문제라면 새로 고칩니다 |
| 승인했는데 안 보인다 | 개념 노트도 함께 승인했는지, 3단계와 4단계를 마쳤는지 확인합니다 |

## 개발자용

의존성을 바꿨다면 잠금 파일을 다시 만듭니다.

```text
pip install uv
uv pip compile pyproject.toml --extra dev --universal --generate-hashes --python-version 3.11 --no-header --no-annotate -o requirements-dev.lock
uv pip compile pyproject.toml -c requirements-dev.lock --universal --generate-hashes --python-version 3.11 --no-header --no-annotate -o requirements.lock
```
