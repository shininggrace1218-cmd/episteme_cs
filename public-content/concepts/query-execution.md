---
id: c-query-execution
slug: query-execution
title: 쿼리 실행
title_en: Query Execution
aliases:
- 실행 계획
- query plan
- execution plan
domain: data-systems
tags: []
description: 실행 계획의 연산자들이 데이터를 처리해 결과를 만드는 과정
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 필터를 일찍 적용하면 좋은 이유는?

> [!answer]- 정답
> 이후 연산(조인, 집계, 정렬)이 처리할 행이 줄어 읽기와 메모리, CPU 사용이 함께 줄기 때문이다.

## 정의

엔진이 고른 계획에 따라 스캔, 필터, 조인, 집계 같은 연산자를 차례로 적용해 결과를 만드는 과정이다.

## 예시

`EXPLAIN`을 앞에 붙이면 엔진이 고른 계획을 볼 수 있다. 전체 스캔인지 인덱스를 쓰는지 확인하는 첫 단계다.

## 한계와 대안

계획의 예상 행 수는 추정치다. 실제 행 수와 크게 다르면 통계를 갱신하거나 질의를 다시 써야 한다.

## 작동 원리

연산자들이 나무 모양으로 이어져 아래에서 위로 데이터를 넘긴다. 필터를 가능한 한 일찍 적용하고(predicate pushdown) 필요한 열만 읽으면(projection pushdown) 넘기는 양이 준다.

## 출처

- AI가 작성한 일반 설명입니다. 중요한 내용은 공식 문서로 확인하세요.

## 존재 이유

같은 결과라도 실행 방법에 따라 걸리는 시간이 크게 다르다. 과정을 알면 왜 느린지 설명하고 고칠 수 있다.
