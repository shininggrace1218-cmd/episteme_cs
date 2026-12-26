---
id: c-json
slug: json
title: JSON
title_en: JavaScript Object Notation
aliases:
- 제이슨
domain: data-systems
tags: []
description: 이름과 값의 쌍과 목록으로 중첩 구조를 표현하는 텍스트 형식
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[적용]** 같은 데이터를 JSON과 CSV로 저장할 때 각각 유리한 경우는?

> [!answer]- 정답
> 중첩되거나 항목마다 필드가 다르면 JSON, 모양이 일정한 단순한 표면 CSV가 유리하다.

## 정의

객체(이름-값 쌍)와 배열로 데이터를 표현하는 텍스트 형식이다. 문자열, 숫자, 불리언, null을 값으로 쓴다.

## 예시

`{"id": 1, "tags": ["db", "sql"]}`처럼 목록이나 객체를 안에 넣을 수 있다.

## 한계와 대안

날짜형이 없고 주석을 쓸 수 없다. 큰 분석 데이터에는 크고 느리므로 컬럼형 형식이 낫다.

## 작동 원리

텍스트를 읽어(parse) 메모리의 객체로 만들고, 보낼 때는 다시 텍스트로 바꾼다(serialize). 필드 이름이 매번 함께 저장되어 스스로 설명되는 대신 크기가 커진다.

## 출처

- [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259)

## 존재 이유

서로 다른 언어의 프로그램이 데이터를 주고받으려면 공통 표현이 필요하다. 사람도 읽을 수 있고 규칙이 단순하다.
