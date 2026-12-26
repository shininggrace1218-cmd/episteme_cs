---
id: c-permissions
slug: permissions
title: 권한
title_en: Permissions
aliases:
- 접근 제어
- access control
- 인가
- authorization
domain: software-engineering
tags: []
description: 누가 무엇에 어떤 일을 할 수 있는지 정하는 규칙
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 인증과 인가의 차이는?

> [!answer]- 정답
> 인증은 누구인지 확인하는 것, 인가는 그 사람이 이 일을 해도 되는지 판단하는 것이다.

## 정의

어떤 주체(사람·프로그램)가 어떤 대상에 어떤 동작을 할 수 있는지 정하는 규칙이다.

## 예시

파일을 읽기만 하는 자동화에는 읽기 권한만 준다. 토큰이 새어 나가도 데이터를 지울 수는 없다.

## 한계와 대안

너무 세밀하면 관리가 어려워 결국 넓게 열어 두게 된다. 역할로 묶어 관리하는 방법을 함께 쓴다.

## 작동 원리

먼저 누구인지 확인하고(인증, authentication) 그다음 해도 되는지 판단한다(인가, authorization). 둘은 다른 단계다.

## 출처

- AI가 작성한 일반 설명입니다. 중요한 내용은 공식 문서로 확인하세요.

## 존재 이유

실수나 공격의 피해 범위를 줄이려면 필요한 만큼만 허용해야 한다(최소 권한).
