---
id: c-github-actions
slug: github-actions
title: GitHub Actions
title_en: GitHub Actions
aliases:
- 깃허브 액션
domain: software-engineering
tags: []
description: 저장소의 사건에 맞춰 작업을 실행하는 GitHub의 자동화 기능
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[적용]** 한 job에서 만든 파일을 다른 job에서 바로 쓸 수 없는 이유와 해결책은?

> [!answer]- 정답
> job마다 환경이 새로 시작되기 때문이다. artifact로 올려 다음 job에서 내려받는다.

## 정의

push나 일정 같은 사건에 맞춰 정해 둔 작업을 실행하는 GitHub의 자동화 기능이다.

## 예시

main에 push하면 테스트를 실행하고 정적 사이트를 만들어 GitHub Pages에 배포한다.

## 한계와 대안

외부 action은 남의 코드이므로 출처와 권한을 확인한다. 워크플로에는 꼭 필요한 권한만 준다.

## 작동 원리

`.github/workflows`의 YAML 파일에 사건, 작업(job), 단계(step)를 적는다. 작업은 runner에서 실행되고 각 작업은 기본적으로 새 환경에서 시작한다.

## 출처

- [GitHub Actions 문서](https://docs.github.com/ko/actions)

## 존재 이유

별도 자동화 서버를 운영하지 않고 저장소 안에서 CI/CD를 설정하기 위해서다.
