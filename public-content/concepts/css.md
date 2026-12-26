---
id: c-css
slug: css
title: CSS
title_en: Cascading Style Sheets
aliases:
- 스타일시트
domain: web-networking
tags: []
description: 문서의 모양과 배치를 정하는 언어
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[적용]** 작성한 CSS가 적용되지 않을 때 먼저 확인할 것은?

> [!answer]- 정답
> 선택자가 대상과 맞는지, 더 높은 우선순위의 규칙이 덮어썼는지 개발자 도구에서 확인한다.

## 정의

HTML 요소의 색, 크기, 배치 같은 **표현**을 정하는 언어다.

## 예시

색을 변수로 정의해 두면 변수 값만 바꿔 밝은 화면과 어두운 화면을 전환할 수 있다.

## 한계와 대안

규칙이 많아지면 어느 것이 적용되는지 알기 어렵다. 이름 규칙과 범위를 정해 관리해야 한다.

## 작동 원리

선택자로 대상을 고르고 속성을 적용한다. 규칙이 겹치면 우선순위(명시도와 순서)에 따라 하나가 이긴다. 화면 너비에 따라 다른 규칙을 적용할 수도 있다.

## 출처

- [MDN CSS](https://developer.mozilla.org/en-US/docs/Web/CSS)

## 존재 이유

내용과 모양을 섞어 두면 디자인을 바꿀 때 모든 문서를 고쳐야 한다. 둘을 나누면 한 곳만 고치면 된다.
