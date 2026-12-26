---
id: c-github
slug: github
title: GitHub
title_en: GitHub
aliases:
- 깃허브
domain: software-engineering
tags: []
description: Git 저장소를 호스팅하고 협업 기능을 더한 서비스
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** Git과 GitHub의 차이는?

> [!answer]- 정답
> Git은 내 컴퓨터에서 이력을 관리하는 도구이고, GitHub는 그 저장소를 보관하고 협업하게 해 주는 서비스다.

## 정의

Git 저장소를 인터넷에서 보관하고 코드 검토, 이슈, 자동화 같은 협업 기능을 제공하는 서비스다.

## 예시

저장소에 push하면 GitHub Actions가 테스트를 실행하고, 통과하면 웹사이트를 배포하게 할 수 있다.

## 한계와 대안

Git과 GitHub는 다르다. Git은 인터넷 없이도 동작하며, GitHub 말고도 비슷한 서비스가 있다.

## 작동 원리

내 컴퓨터의 커밋을 push로 올리고 다른 사람의 변경을 pull로 받는다. 변경을 합치기 전에 pull request로 검토한다.

## 출처

- [GitHub 문서](https://docs.github.com/ko)

## 존재 이유

Git만으로는 저장소를 공유할 장소와 검토 절차가 없다. 그 부분을 서비스로 제공한다.
