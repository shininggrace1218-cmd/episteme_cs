---
id: c-javascript
slug: javascript
title: JavaScript
title_en: JavaScript
aliases:
- 자바스크립트
- JS
domain: web-networking
tags: []
description: 브라우저에서 동작을 구현하는 대표적인 프로그래밍 언어
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 비동기 처리가 여러 스레드로 동시에 실행한다는 뜻인가?

> [!answer]- 정답
> 아니다. 기다리는 동안 다른 일을 처리하도록 순서를 조정하는 것이다. 내 코드는 기본적으로 한 스레드에서 실행된다.

## 정의

웹페이지에 동작을 더하는 프로그래밍 언어다. 브라우저 밖에서는 Node.js 같은 런타임에서도 실행된다.

## 예시

무거운 계산을 한 번에 돌리면 그동안 버튼도 눌리지 않는다. 화면을 그리는 일도 같은 스레드에서 하기 때문이다.

## 한계와 대안

브라우저의 보안 제약 안에서만 동작한다. 무거운 계산은 Web Worker나 WebAssembly로 넘기는 것이 좋다.

## 작동 원리

기본적으로 한 스레드에서 일을 차례로 처리한다(event loop). 오래 걸리는 네트워크 요청은 맡겨 두고, 끝나면 이어서 처리한다(비동기).

## 출처

- [MDN JavaScript](https://developer.mozilla.org/en-US/docs/Web/JavaScript)

## 존재 이유

문서를 다시 받지 않고도 입력에 반응하고 내용을 바꿀 수 있어야 웹이 응용 프로그램처럼 쓰일 수 있다.
