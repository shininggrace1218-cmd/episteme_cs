---
id: c-sql
slug: sql
title: SQL
title_en: Structured Query Language
aliases:
- 에스큐엘
- 질의어
domain: data-systems
tags: []
description: 원하는 결과를 선언해 관계형 데이터를 다루는 언어
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** SELECT에서 만든 별칭을 WHERE에서 쓸 수 없는 경우가 많은 이유는?

> [!answer]- 정답
> 논리적 처리 순서에서 WHERE가 SELECT보다 먼저라 그때는 별칭이 아직 없기 때문이다.

**[적용]** WHERE와 HAVING은 언제 각각 쓰는가?

> [!answer]- 정답
> WHERE는 묶기 전의 행을, HAVING은 묶은 뒤의 그룹을 거른다. 미리 거를 수 있는 조건은 WHERE에 두는 편이 읽는 양을 줄인다.

## 정의

관계형 데이터를 정의하고 조회·수정하는 표준 언어다. **어떻게** 찾을지가 아니라 **무엇을** 원하는지를 적는 선언형 언어다.

## 예시

`SELECT line, SUM(qty) FROM output WHERE day = '2026-01-01' GROUP BY line`은 읽는 방법을 전혀 말하지 않는다.

## 한계와 대안

제품마다 문법과 함수가 조금씩 다르다. 복잡한 절차나 재귀적 처리는 다른 언어가 더 읽기 쉬울 수 있다.

## 작동 원리

논리적으로는 FROM → WHERE → GROUP BY → HAVING → SELECT → ORDER BY 순으로 해석한다. 실제 실행 순서는 결과가 같은 범위에서 엔진이 바꿀 수 있다.

## 출처

- AI가 작성한 일반 설명입니다. 중요한 내용은 공식 문서로 확인하세요.

## 존재 이유

저장 방식이 바뀔 때마다 조회 프로그램을 고치지 않기 위해서다. 사용자는 결과를 표현하고 방법은 엔진이 고른다.
