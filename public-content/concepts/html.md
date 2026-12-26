---
id: c-html
slug: html
title: HTML
title_en: HyperText Markup Language
aliases: []
domain: web-networking
tags: []
description: 웹 문서의 구조와 의미를 표시하는 언어
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** 모양이 같아도 알맞은 태그를 써야 하는 이유는?

> [!answer]- 정답
> 태그가 의미를 전달해 키보드 조작, 화면 낭독기, 검색이 올바르게 동작하기 때문이다.

## 정의

제목, 문단, 링크, 표 같은 문서의 **구조와 의미**를 태그로 표시하는 언어다.

## 예시

`<button>`을 쓰면 키보드 조작과 화면 낭독이 기본으로 되지만, 버튼처럼 꾸민 `<div>`는 그렇지 않다.

## 한계와 대안

모양은 CSS, 복잡한 동작은 JavaScript가 맡는다. HTML만으로 계산을 하지는 못한다.

## 작동 원리

브라우저가 태그를 읽어 나무 모양의 구조(DOM)를 만들고, 여기에 스타일과 동작이 붙는다.

## 출처

- [MDN HTML](https://developer.mozilla.org/en-US/docs/Web/HTML)

## 존재 이유

화면 크기나 기기가 달라도 내용의 구조를 알 수 있어야 브라우저, 검색 엔진, 화면 낭독기가 각자 알맞게 처리할 수 있다.
