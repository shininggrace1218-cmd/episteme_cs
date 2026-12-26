---
id: c-runner
slug: runner
title: 러너
title_en: Runner
aliases:
- GitHub Runner
- self-hosted runner
domain: software-engineering
tags: []
description: 자동화 작업을 실제로 실행하는 컴퓨터
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 공개 저장소에 self-hosted runner를 연결하는 것이 위험한 이유는?

> [!answer]- 정답
> 누구나 보낼 수 있는 변경에 담긴 코드가 내 컴퓨터와 내부망에서 실행될 수 있기 때문이다.

## 정의

워크플로의 작업을 실제로 실행하는 컴퓨터(또는 가상 머신)다. GitHub가 제공하는 것과 직접 운영하는 것(self-hosted)이 있다.

## 예시

내부망의 데이터에 접근해야 하는 작업은 그 안에 둔 self-hosted runner에서만 실행할 수 있다.

## 한계와 대안

self-hosted runner는 관리 책임이 나에게 있고, 공개 저장소에 연결하면 외부인의 코드가 실행될 위험이 있다.

## 작동 원리

대기하던 runner가 작업을 받아 코드를 내려받고 단계를 실행한 뒤 결과를 보고한다. GitHub 제공 runner는 작업마다 새 환경이다.

## 출처

- AI가 작성한 일반 설명입니다. 중요한 내용은 공식 문서로 확인하세요.

## 존재 이유

자동화에 적힌 명령을 수행할 장소가 필요하다. 작업에 따라 운영체제나 내부망 접근이 달라야 하기도 한다.
