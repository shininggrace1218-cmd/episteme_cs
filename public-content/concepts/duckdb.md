---
id: c-duckdb
slug: duckdb
title: DuckDB
title_en: DuckDB
aliases:
- 덕디비
domain: data-systems
tags: []
description: 프로그램 안에서 실행되는 분석용 관계형 데이터베이스
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** DuckDB가 '서버 없이' 동작한다는 말의 뜻은?

> [!answer]- 정답
> 따로 켜 둔 DB 프로세스에 접속하는 것이 아니라, 내 프로그램 안의 라이브러리로 같은 프로세스에서 질의를 처리한다는 뜻이다.

## 정의

별도 서버 없이 프로그램 안에 포함되어 실행되는 **분석용** 관계형 DBMS다.

## 예시

`SELECT count(*) FROM 'data/*.parquet'`처럼 파일 이름을 그대로 쓴다.

## 한계와 대안

여러 사용자가 동시에 자주 쓰는 거래 시스템을 대신하지는 않는다. 한 데이터베이스 파일에 여러 프로세스가 동시에 쓰는 데도 제약이 있다.

## 작동 원리

컬럼 단위로 값을 묶음(vector)으로 처리하고 여러 코어를 쓴다. CSV·Parquet 같은 바깥 파일을 테이블처럼 바로 질의할 수 있다.

## 출처

- [DuckDB 문서](https://duckdb.org/docs/)

## 존재 이유

개인 컴퓨터의 데이터를 분석하려고 서버를 설치하고 데이터를 옮기는 일은 부담이 크다. SQLite의 간편함을 분석 작업에 가져온 것으로 이해할 수 있다.
