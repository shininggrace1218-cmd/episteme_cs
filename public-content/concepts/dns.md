---
id: c-dns
slug: dns
title: DNS
title_en: Domain Name System
aliases:
- 도메인 네임 시스템
domain: web-networking
tags: []
description: 도메인 이름을 IP 주소 같은 정보로 바꿔 주는 분산 시스템
origin: seed
created_at: '2026-12-27T00:00:00+09:00'
updated_at: '2026-12-27T00:00:00+09:00'
schema_version: '1.0'
---
## 검증 질문

**[설명]** DNS 변경이 늦게 반영되는 이유는?

> [!answer]- 정답
> 각 단계의 서버와 기기가 이전 답을 TTL 동안 캐시하기 때문이다.

## 정의

`example.com` 같은 이름을 IP 주소 등의 정보로 바꿔 주는 전 세계 규모의 분산 시스템이다.

## 예시

도메인 설정을 바꿨는데 바로 반영되지 않는 것은 이전 답이 여러 곳에 캐시되어 있기 때문이다.

## 한계와 대안

이름을 찾아 줄 뿐 연결의 안전을 보장하지 않는다. 안전한 통신은 HTTPS가 맡는다.

## 작동 원리

이름의 뒤쪽부터(루트 → com → example.com) 담당 서버를 찾아가 답을 얻고, 정해진 시간(TTL) 동안 그 답을 저장해 둔다.

## 출처

- [RFC 1034](https://www.rfc-editor.org/rfc/rfc1034)

## 존재 이유

사람은 숫자보다 이름을 기억하기 쉽고, 이름을 쓰면 서버 주소가 바뀌어도 사용자는 그대로 접속할 수 있다.
