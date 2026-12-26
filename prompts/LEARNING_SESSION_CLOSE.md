# 학습 반영: Learning Update Package 만들기

대화에서 일어난 학습을 JSON 하나로 정리한다. 이 파일은 **제안**이며, 로컬 EPISTEME가 검증하고 사용자가 승인해야 저장된다.

## 순서

1. 이 대화에서 볼 수 있는 범위를 확인한다. 잘려서 못 보는 부분이 있으면 `uncertainties`에 적고 사용자에게도 알린다.
2. 의미 있는 사건만 고른다: 새로운 질문, 드러난 공백, 스스로 한 설명, 오개념 발견과 교정, 개념 연결, 적용, 전이, 복습 결과. 단순한 정보 확인은 넣지 않는다.
3. `EPISTEME_CONTEXT.md`의 색인에서 기존 개념 ID를 찾아 `concept_id`에 적는다. 없으면 새 개념으로 만들고 `concept_id`는 뺀다. **ID를 지어내지 않는다.**
4. 근거(evidence)를 먼저 만들고, 평가가 그 근거를 가리키게 한다.
5. 아래 확인 목록을 점검한 뒤 JSON만 출력한다. 주석, 말줄임표, 끝 쉼표를 넣지 않는다.

## 전체 모양

필수는 `schema_version`, `package_id`, `created_at`뿐이다. 쓸 내용이 없는 목록은 생략한다.

```json
{
  "schema_version": "1.0",
  "package_id": "pkg-20260105-indexing-7f3a",
  "source_session": {"platform": "ChatGPT", "title": "인덱스가 빠른 이유", "ref": null, "model": null},
  "observed_period": {"start": "2026-01-05", "end": "2026-01-05"},
  "created_at": "2026-01-05T22:10:00+09:00",
  "base_revision": "rev-컨텍스트에 적힌 값, 모르면 unknown",
  "concepts": [
    {"ref": "c1", "concept_id": "c-indexing", "title": "인덱싱", "sections": {"first_question": "왜 전체를 읽지 않아도 되는가?"}},
    {"ref": "c2", "title": "B-트리", "title_en": "B-Tree", "aliases": ["B tree"], "domain": "data-systems", "description": "정렬을 유지하며 적은 단계로 값을 찾는 나무 구조", "sections": {"definition": "...", "mechanism": "..."}}
  ],
  "edges": [
    {"source": "c1", "target": "c2", "relation_type": "uses", "rationale": "흔한 인덱스가 B-트리로 구현된다"}
  ],
  "evidence": [
    {"ref": "e1", "kind": "user_explanation", "demonstrates": ["recognition", "explanation"], "polarity": "positive", "occurred_at": "2026-01-05T21:40:00+09:00", "content": "사용자가 실제로 한 말 또는 충실한 요약", "content_type": "quote", "ai_assistance": "none", "concept_refs": ["c1"], "verification_status": "ai_checked", "public_summary": "인덱스의 탐색 과정을 자기 말로 설명함"}
  ],
  "learning_events": [
    {"ref": "v1", "event_type": "independent_explanation", "occurred_at": "2026-01-05T21:40:00+09:00", "concept_refs": ["c1"], "observed_behavior": "도움 없이 탐색 과정을 설명했다.", "interpretation": "추정이면 추정이라고 쓴다", "evidence_refs": ["e1"], "ai_assistance": "none", "public_summary": "인덱스의 원리를 설명함"}
  ],
  "assessments": [
    {"concept_ref": "c1", "assessed_at": "2026-01-05T21:45:00+09:00", "rubric_version": "v1", "assessor": {"type": "ai", "model": null}, "evidence_refs": ["e1"],
     "dimensions": {"recognition": {"score": 80, "confidence": 0.7, "rationale": "정의가 정확함"}, "mechanism": {"score": 70, "confidence": 0.6, "rationale": "단계를 설명했으나 갱신 비용은 언급하지 않음"}, "application": null},
     "proposed_level": "L2", "change_explanation": "처음으로 스스로 설명함", "uncertainty": "실제 적용은 확인하지 않음"}
  ],
  "questions": [
    {"text": "인덱스를 많이 만들면 왜 쓰기가 느려지는가?", "status": "new", "importance": "medium", "concept_refs": ["c1"], "next_step": "INSERT 때 일어나는 일을 따라가 보기"}
  ],
  "review_tasks": [
    {"concept_ref": "c1", "kind": "apply", "prompt": "쓰기가 많은 테이블에 인덱스를 몇 개 두겠는가?", "answer": "꼭 필요한 최소한. 쓸 때마다 모두 갱신하기 때문이다.", "due": "2026-01-15"}
  ],
  "growth_drafts": [
    {"kind": "observation", "title": "읽지 않아도 되는 이유를 찾다", "date": "2026-01-05", "body": "관찰된 사실, 해석, 불확실한 점, 남은 과제를 나누어 쓴다. 다른 노트는 [[인덱싱]]처럼 연결한다.", "concept_refs": ["c1"], "evidence_refs": ["e1"], "uncertainties": ["적용 능력 미확인"]}
  ],
  "profile_patch": [
    {"op": "add", "field": "interests", "value": "데이터베이스 내부 구조", "basis": "observed", "evidence_refs": ["e1"]}
  ],
  "competencies": [], "projects": [], "sources": [],
  "uncertainties": ["대화 앞부분은 볼 수 없었음"]
}
```

## 값 목록

| 필드 | 쓸 수 있는 값 |
|---|---|
| `domain` | computer-systems, data-systems, web-networking, software-engineering, mathematics, probability-statistics, operations-research, manufacturing-systems, artificial-intelligence, chemistry, general |
| `sections` | definition, why, mechanism, example, limits, first_question, gaps, misconceptions, confirmed, checks, next_questions, sources |
| `relation_type` | is_a, part_of, prerequisite_of, uses, runs_on, stores, transfers, applies_to, corrects, contrasts_with, analogous_to, related_to |
| `event_type` | question, gap_discovered, explanation_received, independent_explanation, misconception_detected, misconception_corrected, conceptual_connection, breakthrough, application, transfer, review, forgetting_observed, reassessment, project_milestone, user_correction |
| `outcome` (review일 때 필수로 여긴다) | pass, partial, fail |
| `evidence.kind` | user_statement, user_explanation, quiz_answer, test_result, project_artifact, external_certification, self_report, ai_observation |
| `demonstrates` | recognition, explanation, integration, application, transfer, limits |
| `polarity` | positive, negative, mixed |
| `ai_assistance` | none(도움 없음), hint(힌트만), guided(단계별 안내), substantial(상당 부분), full(대부분 AI), unknown |
| `content_type` | quote(실제 발언 그대로), paraphrase, summary, result |
| `profile_patch.field` | intro(op는 set), background, interests, goals, confirmed_competencies, unverified_areas, learning_traits, recent_changes, key_questions, priority_gaps, preferences |
| `basis` | user_stated, observed, ai_inferred(근거 필수) |

관계 방향은 `source → target`이다. `A prerequisite_of B`는 "B를 배우기 전에 A가 필요하다", `A is_a B`는 "A는 B의 한 종류", `A part_of B`는 "A는 B의 일부"라는 뜻이다.

## 평가 규칙

항목별 기준은 `ASSESSMENT_RUBRIC.md`를 따른다. 로컬 검증기가 아래를 강제하므로 어기면 반영되지 않는다.

- 점수가 있는 항목에는 근거가 있어야 한다. 근거가 없으면 `null`.
- 0점은 모르거나 틀렸다는 것이 `polarity: negative` 근거로 관찰된 경우에만 쓴다.
- 독립 수행 근거(none 또는 hint)가 없으면 50점까지만 인정된다.
- L2에는 스스로 한 설명, L3에는 스스로 한 적용, L4에는 다른 맥락으로의 전이 근거가 필요하다.
- 이번에 확인한 항목만 적는다. 적지 않은 항목은 이전 값이 유지된다.
- 이전 평가가 틀렸다면 새 평가의 `supersedes`에 컨텍스트에 있는 평가 ID를 적는다.
- 오개념이 드러나면 낮춘 점수, `misconception_detected`, 부정 근거를 함께 남긴다.

## 보내기 전 확인

- [ ] 모든 `*_refs`가 이 파일의 `ref`나 컨텍스트에 있는 실제 ID를 가리킨다.
- [ ] 날짜는 실제로 일어난 날이다. 모르면 대화 날짜를 쓰고 `uncertainties`에 적는다.
- [ ] `quote`는 사용자가 실제로 쓴 문장이다. 고쳤다면 `paraphrase`로 바꾼다.
- [ ] 회사명, 내부 시스템, 내부 수치, 다른 사람의 정보가 없다. `public_summary`에는 특히 없어야 한다.
- [ ] 모델 이름을 확실히 모르면 `null`이다.
- [ ] JSON이 끝까지 닫혔다. 길어서 잘릴 것 같으면 사건을 줄이거나 두 패키지로 나누고 `package_id`를 다르게 한다.
