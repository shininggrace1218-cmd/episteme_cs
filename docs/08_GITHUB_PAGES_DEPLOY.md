# 웹사이트 올리기

공개 저장소와 GitHub Pages를 쓰면 서버 비용이 없고 PC를 켜 둘 필요도 없습니다. 예상 주소는 `https://shininggrace1218-cmd.github.io/episteme_cs/`이며, 실제 배포가 끝나야 열립니다. 현재 배포 여부는 [STATUS.md](STATUS.md)에 있습니다.

## 처음 한 번

1. GitHub의 저장소 페이지에서 `Settings` → `Pages`로 갑니다.
2. `Build and deployment`의 `Source`를 **GitHub Actions**로 바꿉니다.
3. `Actions` 탭 → `Pages` → `Run workflow`를 누릅니다.
4. 초록색 체크가 뜨면 주소가 표시됩니다.

## 이후

`main` 브랜치에 새 커밋이 올라가면 검사 → 시험 → 빌드 → 배포가 자동으로 실행됩니다. 하나라도 실패하면 배포하지 않고 이전 사이트가 그대로 남습니다.

관리 화면에서 올리려면 PC의 Git이 GitHub에 로그인되어 있어야 합니다. 처음에는 PowerShell에서 한 번 `git push`를 실행하면 로그인 창이 열립니다. 관리 화면은 비밀번호나 토큰을 받거나 저장하지 않습니다.

```powershell
git config --global user.name "표시할 이름"
git config --global user.email "GitHub 설정의 noreply 주소"
```

커밋에 적히는 이메일도 공개됩니다. GitHub의 `Settings` → `Emails`에 있는 `…@users.noreply.github.com` 주소를 쓰면 실제 주소가 드러나지 않습니다.

## 저장소 이름이나 주소가 바뀌면

`site/site.config.json`의 `base_url`과 `repo_url`을 고칩니다. 배포할 때는 GitHub가 알려 주는 실제 주소를 쓰므로 하위 경로와 사용자 사이트(root)에서 모두 동작합니다.

## 한도

공식 문서 기준으로 사이트 크기는 1GB까지, 전송량은 한 달 100GB(권고 한도)이고, 배포는 10분 안에 끝나야 합니다. 상업 거래용 호스팅이나 비밀번호·카드번호를 주고받는 용도로는 쓸 수 없습니다. 공개 저장소에서는 표준 GitHub 실행 환경을 무료로 쓸 수 있습니다. 바뀔 수 있으니 [GitHub 문서](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)를 확인하세요.

## 실패했을 때

`Actions` 탭에서 빨간 항목을 엽니다.

| 단계 | 뜻 |
|---|---|
| 공개 자료 검사 | `public-*` 파일을 직접 고쳤거나 비밀 값이 발견됨. 관리 화면에서 다시 공개 자료를 만듭니다 |
| configure-pages | Pages의 Source가 GitHub Actions가 아님. 위의 "처음 한 번"을 확인합니다 |
| 시험 | 코드 문제. 로그를 복사해 개발 담당 AI에게 전달합니다 |

## 회사 PC에서 보기

공개 사이트는 누구나 볼 수 있지만 회사 정책이 막으면 열리지 않습니다. 우회하지 않습니다.
