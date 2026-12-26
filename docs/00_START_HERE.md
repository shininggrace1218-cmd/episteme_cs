# 처음 시작하기

EPISTEME는 ChatGPT와 공부한 내용을 내 컴퓨터에 기록하고, 이해가 어떻게 바뀌는지 보여 주며, 내가 승인한 것만 웹사이트로 공개하는 도구입니다.

## 한 번만 하는 준비 (약 20분)

1. **Python 설치**: <https://www.python.org/downloads/>에서 3.11 이상을 받습니다. 설치 첫 화면에서 `Add python.exe to PATH`를 켭니다.
2. **이 저장소 받기**: Git이 있으면 PowerShell에서 아래를 실행합니다. 나중에 웹사이트에 올리려면 Git으로 받아야 합니다.
   ```powershell
   cd $HOME\Documents
   git clone https://github.com/shininggrace1218-cmd/episteme_cs.git
   cd episteme_cs
   ```
3. **설치**: 폴더에서 `setup.cmd`를 두 번 클릭하거나 PowerShell에서 실행합니다.
   ```powershell
   .\setup.cmd
   ```
   비공개 작업공간을 둘 폴더를 묻습니다. 저장소 **밖**의 새 폴더를 적습니다. 예: `C:\EPISTEME_PRIVATE`
   `문서` 폴더는 OneDrive로 동기화될 때가 많으니, 비공개 기록을 클라우드에 올리고 싶지 않다면 다른 위치를 고르세요.
4. **관리 화면 열기**
   ```powershell
   .\start.cmd
   ```
   브라우저에 `http://127.0.0.1:8765`가 열립니다. 이 컴퓨터에서만 볼 수 있습니다.
5. **공개 금지어 등록**: 현황 화면의 설정에 회사명, 사내 시스템 이름처럼 절대 공개하면 안 되는 낱말을 적습니다.
6. **ChatGPT 준비**: [06_CHATGPT_SETUP.md](06_CHATGPT_SETUP.md)를 따라 합니다.

## 매일 쓰는 순서

| 어디서 | 하는 일 |
|---|---|
| ChatGPT (휴대폰, PC) | `EPISTEME — Learning` 프로젝트에서 자유롭게 묻고 공부합니다 |
| ChatGPT | 끝낼 때 `오늘 학습 반영해 줘`라고 말하고 JSON을 받습니다 |
| 관리 화면 > 학습 반영 | JSON을 넣고 바뀔 내용을 확인한 뒤 반영합니다 |
| 관리 화면 > 컨텍스트 | 새 컨텍스트를 만들어 ChatGPT 프로젝트의 이전 파일과 바꿉니다 |
| Obsidian (선택) | 작업공간의 `vault` 폴더를 열어 읽고 고칩니다 |
| 관리 화면 > 공개 (가끔) | 보여 주고 싶은 것만 골라 승인하고 올립니다 |

휴대폰에서 받은 JSON은 나중에 PC에서 넣어도 됩니다. 날짜 순서대로 계산합니다.

## 더 알아보기

[학습 흐름](05_LEARNING_WORKFLOW.md) · [Obsidian](07_OBSIDIAN_GUIDE.md) · [웹사이트 올리기](08_GITHUB_PAGES_DEPLOY.md) · [글 고치기와 공개](09_EDIT_AND_PUBLISH.md) · [교과서 출력](10_EXPORT_AND_PRINT.md) · [보안](11_SECURITY_PRIVACY.md) · [문제가 생겼을 때](12_TROUBLESHOOTING.md)
