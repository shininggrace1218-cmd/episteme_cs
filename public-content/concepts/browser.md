---
id: c-browser
slug: browser
title: 브라우저
title_en: Web Browser
aliases:
- 웹 브라우저
domain: web-networking
tags: []
description: 웹 자원을 받아 해석하고 화면으로 보여 주는 프로그램
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 브라우저가 웹페이지의 코드를 격리해 실행하는 이유는?

> [!answer]- 정답
> 방문만 해도 남의 코드가 실행되므로, 내 파일과 다른 사이트의 정보를 훔치지 못하게 해야 하기 때문이다.

## 정의

주소의 자원을 받아 HTML·CSS·JavaScript를 해석하고 화면으로 보여 주는 프로그램이다.

## 예시

페이지를 연 뒤 개발자 도구의 Network 탭을 보면 어떤 파일을 차례로 받았는지 알 수 있다.

## 한계와 대안

메모리와 계산 자원, 보안 제약이 있다. 다른 출처의 데이터는 서버가 허락해야 읽을 수 있다(CORS).

## 작동 원리

HTML로 문서 구조(DOM)를, CSS로 스타일을 만든 뒤 배치하고 그린다. JavaScript는 격리된 환경에서 실행되며 사용자의 파일을 마음대로 읽지 못한다.

## 출처

- [MDN: 브라우저는 어떻게 동작하는가](https://developer.mozilla.org/en-US/docs/Web/Performance/Guides/How_browsers_work)

## 존재 이유

문서와 앱을 설치 없이 같은 방식으로 열어 보기 위해서다.
