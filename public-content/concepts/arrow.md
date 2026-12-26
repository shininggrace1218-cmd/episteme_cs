---
id: c-arrow
slug: arrow
title: Arrow
title_en: Apache Arrow
aliases:
- 애로우
domain: data-systems
tags: []
description: 메모리 안에서 컬럼형 데이터를 표현하는 공통 규격
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** Arrow와 Parquet은 둘 다 컬럼형인데 무엇이 다른가?

> [!answer]- 정답
> Arrow는 메모리에서 바로 계산하고 넘기기 위한 배치이고, Parquet은 디스크에 작게 저장하기 위해 인코딩·압축한 파일 형식이다.

## 정의

메모리에 올린 컬럼형 데이터의 배치를 정한 공통 규격과 라이브러리다.

## 예시

질의 엔진의 결과를 Arrow로 받으면 데이터프레임 도구가 변환을 최소화해 바로 쓸 수 있다.

## 한계와 대안

주 목적은 보관이 아니라 처리와 교환이다. 오래 저장할 파일은 보통 압축이 좋은 Parquet을 쓴다.

## 작동 원리

값은 이어진 버퍼에, 빈 값 여부는 별도의 비트맵에 둔다. 같은 규격을 이해하는 프로그램은 복사 없이 같은 메모리를 읽을 수 있다.

## 출처

- [Apache Arrow](https://arrow.apache.org/)

## 존재 이유

도구마다 메모리 표현이 다르면 데이터를 넘길 때마다 변환하고 복사해야 한다. 같은 배치를 쓰면 그 비용을 줄일 수 있다.
