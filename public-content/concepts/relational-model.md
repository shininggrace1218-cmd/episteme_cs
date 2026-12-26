---
id: c-relational-model
slug: relational-model
title: 관계형 모델
title_en: Relational Model
aliases:
- 관계형 데이터베이스
- RDB
- relational database
domain: data-systems
tags: []
description: 데이터를 행과 열의 관계로 표현하고 키로 연결하는 모델
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 정규화를 하면 좋은 점과 비용은?

> [!answer]- 정답
> 중복과 갱신 오류가 줄지만, 조회할 때 조인이 늘어날 수 있다.

## 정의

데이터를 행과 열을 가진 **관계**(테이블)로 표현하고, 값(키)으로 서로 연결하는 모델이다.

## 예시

제품 이름을 주문마다 적지 않고 제품 ID만 적으면, 이름이 바뀌어도 한 곳만 고치면 된다.

## 한계와 대안

분석용으로는 조인을 줄이려고 일부러 중복을 두기도 한다. 모양이 자주 바뀌는 중첩 데이터는 다른 모델이 편할 수 있다.

## 작동 원리

기본 키로 행을 구분하고 외래 키로 다른 테이블을 가리킨다. 중복을 줄이도록 나누고(정규화), 조회할 때 조인으로 합친다.

## 출처

- [Codd, A Relational Model of Data for Large Shared Data Banks (1970)](https://doi.org/10.1145/362384.362685)

## 존재 이유

이전 방식은 저장 구조를 따라 길을 찾아야 해서 구조가 바뀌면 프로그램도 깨졌다. 논리적 표현과 물리적 저장을 분리하려는 것이 핵심 동기다.
