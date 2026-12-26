# 데이터 정의

규격 버전 1.0. 기계가 읽는 규격은 저장소의 `schemas/`와 공개 사이트의 `data/schemas/`에 있다. 필드 이름은 영어, 내용은 한국어가 기본이다.

## 공통 규칙

- **ID**는 한 번 정하면 바뀌지 않는다. 이름이나 파일 이름을 바꿔도 같다. `c-` 개념, `r-` 관계, `e-` 근거, `le-` 학습 사건, `a-` 평가, `q-` 질문, `g-` 성장 글, `k-` 역량, `j-` 프로젝트.
- **시각**은 ISO 8601이다. `occurred_at`/`assessed_at`은 실제로 일어난 때, `recorded_at`은 이 시스템에 기록된 때다. 날짜만 있으면 하루 단위로 안다는 뜻이다.
- **null은 0이 아니라 미확인**이다. 빈 목록은 "없음"이 아니라 "공개된 것이 없음"일 수 있다.
- 공개 파일은 승인한 자료만 담는다. 공개하지 않은 항목을 가리키던 참조는 빠져 있다.
- `data_revision`은 내용으로 계산한다. 내용이 같으면 `generated_at`도 바뀌지 않는다.

## 이해도 값

| 필드 | 뜻 |
|---|---|
| `score` | 확인한 항목의 가중 평균(0~100). `coverage`가 0.35 미만이면 null |
| `provisional` | `score`를 낼 수 없을 때 확인한 항목만의 평균 |
| `coverage` | 확인한 항목의 가중치 합 ÷ 전체 가중치 |
| `confidence` | 근거 품질, 독립성, 반복, 최근성으로 계산한 신뢰도(0~1). 공개 값은 평가 시점 기준 |
| `status` | none, insufficient(coverage 부족), provisional(0.6 미만), estimated |
| `level` | U 미확인, L0 미습득·오개념, L1 인지, L2 설명, L3 적용, L4 전이, L5 숙달. 행동 근거로만 올라간다 |
| `dimensions` | recognition, mechanism, integration, application, transfer, limits. 항목별 0~100 또는 null |
| `delta` | 바로 앞 평가와의 차이. `comparable_with_previous`가 false면 평가한 항목이 달라 직접 비교하기 어렵다 |
| `capped` | 독립 수행 근거가 없어 50점으로 제한한 항목 |
| `human_reviewed` | 사용자가 근거를 읽고 확인했는지 |

모든 값은 AI 추정이다. `assessor.model`은 확인된 경우에만 적고 모르면 `unknown`이다.

## 공개 파일

| 파일 | 내용 |
|---|---|
| `data_manifest.json` | 파일 목록, SHA-256, 라이선스, 한계 |
| `knowledge_index.json` | 개념 색인과 현재 상태 |
| `knowledge_graph.json` | 노드와 의미 관계, 관계 정의 |
| `assessment_history.jsonl` | 평가(`record: assessment`)와 정정(`record: correction`) |
| `learning_events.jsonl` | 학습 사건. `summary`는 공개용 요약 |
| `evidence_index.json` | 근거의 공개용 요약. 원문 인용이 아니다 |
| `profile.json`, `competencies.json`, `projects.json`, `open_questions.json` | 승인한 소개, 역량, 프로젝트, 질문 |

JSONL은 한 줄이 JSON 객체 하나다.

```json
{"record":"assessment","concept_id":"c-indexing","assessed_at":"2026-01-08T21:40:00+09:00","score":71.4,"coverage":0.55,"level":"L2","dimensions":{"recognition":85,"mechanism":75,"integration":60,"application":null,"transfer":null,"limits":null}}
```

(설명용으로 줄인 가상 예시)

## 관계 방향

`source_id → target_id`로 읽는다. 뜻은 `knowledge_graph.json`의 `relation_types[].meaning`에 있다. `prerequisite_of`는 "source를 알아야 target을 배울 수 있다"이다. `symmetric`이 true인 관계는 방향이 없다. `is_a`와 `part_of`만 계층으로 쓰며, 상위가 여러 개면 먼저 기록된 것 아래에 보인다.

## 도움 수준과 근거

`ai_assistance`: none, hint만 독립 수행으로 본다. guided, substantial, full, unknown은 독립 수행으로 보지 않는다. `verification_status`의 `external_verified`는 외부 기관이 확인한 경우에만 쓴다. `basis`는 AI 평가, 본인 보고, 외부 인증을 구분한다.

## 비공개 작업공간

원장 파일은 `ledger/`에 있고 각 줄의 `_chain`이 앞줄과 이어져 있다. 승인 원장은 `approvals/approvals.jsonl`이며 승인한 내용의 사본을 담는다. 노트 형식은 `vault/01_KNOWLEDGE`의 아무 노트나 열어 보면 된다.

## 버전 올리기

- 같은 주 버전(1.x) 안에서는 필드를 추가만 한다. 읽는 쪽은 모르는 필드를 무시한다.
- 주 버전이 바뀌면 변환 도구와 백업을 함께 제공한다. 더 새로운 주 버전의 작업공간은 이전 코드가 열지 않는다. 낮은 버전으로 되돌려 저장하는 것은 지원하지 않는다.
- rubric을 바꾸면 `schemas/rubrics/rubric-새버전.json`을 추가하고 작업공간 설정의 `active_rubric`을 바꾼다. 원래 평가 기록은 그대로 두고 새 가중치로 다시 계산한다.
