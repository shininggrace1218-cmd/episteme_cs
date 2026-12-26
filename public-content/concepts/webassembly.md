---
id: c-webassembly
slug: webassembly
title: WebAssembly
title_en: WebAssembly
aliases:
- WASM
- 웹어셈블리
domain: web-networking
tags: []
description: 브라우저에서 빠르게 실행되는 이진 명령 형식
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** WebAssembly가 JavaScript를 없애지 않는 이유는?

> [!answer]- 정답
> 화면 조작과 브라우저 기능 호출은 JavaScript가 맡고, WebAssembly는 계산이 무거운 부분에 강점이 있어 함께 쓰이기 때문이다.

## 정의

C++나 Rust 같은 언어로 만든 코드를 브라우저 등에서 거의 원래 속도에 가깝게 실행하도록 한 이진 명령 형식이다.

## 예시

데이터베이스 엔진 전체를 WebAssembly로 컴파일하면 설치 없이 브라우저 안에서 질의할 수 있다.

## 한계와 대안

모듈을 내려받는 크기가 있고, 화면 조작이 많은 일에는 이득이 작다. JavaScript를 대체하기보다 보완한다.

## 작동 원리

미리 컴파일된 모듈을 브라우저가 검증한 뒤 기계어로 바꿔 격리된 메모리 안에서 실행한다. 화면이나 네트워크는 JavaScript를 통해 쓴다.

## 출처

- [WebAssembly](https://webassembly.org/)

## 존재 이유

이미 있는 고성능 코드를 웹에서 다시 쓰고, 계산이 많은 작업을 JavaScript보다 예측 가능한 속도로 처리하기 위해서다.
