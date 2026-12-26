---
id: c-duckdb-wasm
slug: duckdb-wasm
title: DuckDB-WASM
title_en: DuckDB-WASM
aliases:
- duckdb wasm
domain: web-networking
tags: []
description: 브라우저 안에서 실행되는 DuckDB
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[전이]** 정적 사이트와 DuckDB-WASM으로 대시보드를 만들 때 권한 관리가 어려운 이유는?

> [!answer]- 정답
> 질의가 사용자 쪽에서 실행되므로 데이터 파일 자체를 브라우저에 줘야 한다. 일부만 보여 주는 화면을 만들어도 파일 전체를 받을 수 있다.

## 정의

DuckDB를 WebAssembly로 컴파일해 **브라우저 안에서** SQL 분석을 할 수 있게 한 것이다.

## 예시

정적 호스팅에 Parquet 파일과 HTML만 올려 두고, 필터를 바꿀 때마다 브라우저에서 SQL을 다시 실행한다.

## 한계와 대안

브라우저의 메모리 한도를 받고 처음에 엔진을 내려받아야 한다. 브라우저로 보낸 데이터는 사용자가 모두 볼 수 있으므로 비공개 데이터에는 맞지 않는다.

## 작동 원리

보통 Web Worker에서 엔진을 실행해 화면이 멈추지 않게 한다. HTTP로 Parquet의 필요한 범위만 받아 처리할 수 있다.

## 출처

- [DuckDB-Wasm 문서](https://duckdb.org/docs/stable/clients/wasm/overview)

## 존재 이유

서버 없이도 방문자의 브라우저에서 데이터를 직접 질의하게 하면, 정적 사이트만으로 분석 화면을 만들 수 있다.
