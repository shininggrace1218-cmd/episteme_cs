---
id: c-github-pages
slug: github-pages
title: GitHub Pages
title_en: GitHub Pages
aliases:
- 깃허브 페이지
domain: software-engineering
tags: []
description: 저장소의 정적 파일을 웹사이트로 공개하는 기능
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[적용]** 내 컴퓨터에서는 되던 사이트가 Pages에서 스타일이 깨진다. 가장 먼저 의심할 것은?

> [!answer]- 정답
> 주소에 저장소 이름이 붙는 하위 경로(base path)다. 절대 경로로 적은 자원이 다른 위치를 가리키게 된다.

## 정의

저장소에서 만든 정적 파일을 웹사이트로 공개해 주는 GitHub의 호스팅 기능이다.

## 예시

링크를 `/style.css`로 쓰면 저장소 이름이 빠진 주소를 찾아 깨질 수 있다. 상대 경로를 쓰면 피할 수 있다.

## 한계와 대안

정적 파일만 제공하며 서버 코드를 실행하지 않는다. 용량과 전송량에 제한이 있다.

## 작동 원리

워크플로가 만든 산출물을 받아 전달한다. 프로젝트 사이트의 주소는 `https://<사용자>.github.io/<저장소>/` 형식이라 하위 경로를 고려해야 한다.

## 출처

- [GitHub Pages 문서](https://docs.github.com/ko/pages)

## 존재 이유

문서나 포트폴리오를 공개하려고 서버를 빌리고 관리하는 부담을 없앤다.
