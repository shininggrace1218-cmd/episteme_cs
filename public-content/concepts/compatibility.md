---
id: c-compatibility
slug: compatibility
title: 버전과 의존성 호환성
title_en: Version and Dependency Compatibility
aliases:
- 의존성
- dependency
- 버전 호환성
- lockfile
domain: software-engineering
tags: []
description: 함께 쓰는 소프트웨어의 버전이 서로 맞는지의 문제
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[적용]** 버전 범위만 적고 잠금 파일이 없으면 어떤 일이 생길 수 있는가?

> [!answer]- 정답
> 설치하는 날짜에 따라 다른 버전이 들어와, 같은 코드가 환경마다 다르게 동작할 수 있다.

## 정의

프로그램이 기대는 라이브러리와 런타임의 버전이 서로 맞물려 동작하는지에 관한 문제다.

## 예시

어제까지 되던 설치가 오늘 실패한다면, 버전을 고정하지 않은 의존성이 새로 나왔을 가능성이 있다.

## 한계와 대안

영원히 고정하면 보안 수정도 받지 못한다. 고정하되 주기적으로 올리고 테스트한다.

## 작동 원리

직접 필요한 것과 허용 범위를 적고, 실제로 설치된 정확한 버전은 잠금 파일(lockfile)에 기록한다. 흔한 규칙(SemVer)은 `주.부.수`에서 주 버전이 바뀌면 호환이 깨질 수 있다는 뜻이다.

## 출처

- [Semantic Versioning](https://semver.org/lang/ko/)

## 존재 이유

대부분의 프로그램은 다른 사람의 코드 위에 만들어진다. 그중 하나만 바뀌어도 내 프로그램이 깨질 수 있다.
