---
id: c-web-worker
slug: web-worker
title: Web Worker
title_en: Web Worker
aliases:
- 웹 워커
domain: web-networking
tags: []
description: 화면과 분리된 스레드에서 JavaScript를 실행하는 기능
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** Worker가 화면을 직접 바꾸지 못하는데 결과는 어떻게 표시하는가?

> [!answer]- 정답
> 계산 결과를 메시지로 화면 스레드에 보내고, 화면 스레드가 DOM을 바꾼다.

## 정의

화면을 담당하는 스레드와 별도로, 뒤에서 JavaScript를 실행하게 해 주는 브라우저 기능이다.

## 예시

큰 파일을 Worker에서 해석하는 동안에도 사용자는 화면을 스크롤할 수 있다.

## 한계와 대안

데이터를 주고받는 비용이 있어 아주 작은 작업은 오히려 느려질 수 있다.

## 작동 원리

메모리를 공유하는 대신 메시지로 데이터를 주고받는다. 기본은 복사이고, 일부 버퍼는 소유권을 넘겨 복사를 피할 수 있다. 화면(DOM)을 직접 만질 수는 없다.

## 출처

- [MDN Web Workers](https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API)

## 존재 이유

무거운 계산이 화면 스레드를 붙잡으면 페이지가 멈춘 것처럼 보인다. 계산을 다른 스레드로 옮기기 위해서다.
