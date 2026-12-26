/* 공개 데이터를 읽고 특정 날짜의 상태와 지표를 계산한다. 정의는 core/episteme/growth.py, mastery.py와 같다. */
(root => {
  'use strict';
  const ORDER = ['U', 'L0', 'L1', 'L2', 'L3', 'L4', 'L5'];
  const STATE = { U: 'unknown', L0: 'misconception', L1: 'learning', L2: 'understood', L3: 'applied', L4: 'mastered', L5: 'mastered' };
  const NAMES = { unknown: '미확인', misconception: '미습득·오개념', learning: '학습 중', understood: '이해 확인', applied: '적용', mastered: '전이·숙달' };
  const LEVELS = { U: '미확인', L0: '미습득·오개념', L1: '인지', L2: '자기 언어로 설명', L3: '적용', L4: '전이', L5: '숙달' };
  const T = s => Date.parse(String(s).length === 10 ? s + 'T00:00:00+09:00' : s);
  const endOf = d => d ? T(d + 'T23:59:59+09:00') : Infinity;
  const localDay = t => new Date(t + 9 * 3600e3).toISOString().slice(0, 10);

  async function load(base) {
    const get = async p => { const r = await fetch(base + 'data/' + p); if (!r.ok) throw new Error(p); return r.text(); };
    const [g, h, e, v, x] = await Promise.all(['knowledge_graph.json', 'assessment_history.jsonl', 'learning_events.jsonl', 'evidence_index.json', 'knowledge_index.json'].map(get));
    const lines = t => t.split('\n').filter(Boolean).map(l => JSON.parse(l));
    return make(JSON.parse(g), lines(h), lines(e), JSON.parse(v).evidence, JSON.parse(x).concepts);
  }
  function make(graph, history, events, evidence, index) {
    const points = {}, fixes = [];
    for (const r of history) r.record === 'assessment' ? (points[r.concept_id] ||= []).push(r) : fixes.push(r);
    for (const k in points) points[k].sort((a, b) => T(a.assessed_at) - T(b.assessed_at) || (a.recorded_at < b.recorded_at ? -1 : 1));
    return { nodes: graph.nodes, edges: graph.edges, relations: graph.relation_types, points, fixes, events, evidence, index };
  }
  /** 날짜 기준 상태. basis가 recorded_at이면 그날까지 기록된 내용만 본다. */
  function stateAt(m, id, date, basis = 'assessed_at') {
    const lim = endOf(date), list = (m.points[id] || []).filter(p => T(p.assessed_at) <= lim && (basis === 'assessed_at' || T(p.recorded_at) <= lim));
    const mis = m.events.filter(e => e.concept_ids.includes(id) && /^misconception_/.test(e.event_type) && T(e.occurred_at) <= lim && (basis === 'assessed_at' || T(e.recorded_at) <= lim))
      .sort((a, b) => T(a.occurred_at) - T(b.occurred_at));
    const open = mis.length && mis[mis.length - 1].event_type === 'misconception_detected';
    const p = list[list.length - 1];
    let level = p ? p.level : open ? 'L0' : 'U';
    if (open && ORDER.indexOf(level) > 2) level = 'L1';
    return { level, state: STATE[level], score: p ? p.score : null, provisional: p ? p.provisional : null, coverage: p ? p.coverage : 0, confidence: p ? p.confidence : null, last: p ? p.assessed_at : null, human: p ? p.human_reviewed : false, point: p, count: list.length };
  }
  const independent = e => ['none', 'hint'].includes(e.ai_assistance) && !['self_report', 'ai_observation'].includes(e.kind);

  function metrics(m, { start = '', end = '', domain = '' } = {}) {
    const lo = start ? T(start) : -Infinity, hi = endOf(end), inn = t => T(t) >= lo && T(t) <= hi;
    const ids = m.nodes.filter(n => !domain || n.domain === domain).map(n => n.id), set = new Set(ids);
    const touch = r => !domain || r.concept_ids.some(c => set.has(c));
    const ev = m.events.filter(e => inn(e.occurred_at) && touch(e));
    const st = ids.map(i => stateAt(m, i, end)), assessed = st.filter(s => s.coverage >= .35), any = st.some(s => s.count);
    let ups = 0; const dates = [], used = new Set();
    for (const i of ids) {
      let prev = 'U';
      for (const p of m.points[i] || []) {
        const t = T(p.assessed_at); if (t > hi) break;
        if (t >= lo) { dates.push(t); if (ORDER.indexOf(p.level) > ORDER.indexOf(prev)) ups++; p.evidence_ids.forEach(x => used.add(x)); }
        prev = p.level;
      }
    }
    const span = (start && end ? hi - lo : dates.length ? (end ? hi : Math.max(...dates)) - (start ? lo : Math.min(...dates)) : 0) / 864e5;
    const evs = m.evidence.filter(e => used.has(e.evidence_id)), rev = ev.filter(e => e.event_type === 'review' && e.outcome);
    const found = ev.filter(e => e.event_type === 'misconception_detected'), fixed = ev.filter(e => e.event_type === 'misconception_corrected' && ['none', 'hint'].includes(e.ai_assistance));
    const trans = m.evidence.filter(e => inn(e.occurred_at) && e.demonstrates.includes('transfer') && independent(e) && e.polarity === 'positive' && touch(e));
    const ratio = (a, b) => ({ value: b >= 3 ? Math.round(a / b * 1000) / 1000 : null, numerator: a, denominator: b, why: b >= 3 ? null : `자료 부족 (${b}건, 최소 3건)`, ratio: true });
    const count = (v, ok, why) => ({ value: ok ? v : null, why: ok ? null : why });
    return {
      breadth: { ...count(assessed.length, any, '평가 기록 없음'), numerator: assessed.length, denominator: ids.length }, depth: ratio(assessed.filter(s => ORDER.indexOf(s.level) >= 3).length, assessed.length),
      connection: count(ev.filter(e => e.event_type === 'conceptual_connection').length, ev.length, '학습 사건 없음'), speed: { ...count(Math.round(ups / span * 3000) / 100, span >= 14, '관찰 기간이 14일 미만'), numerator: ups },
      retention: ratio(rev.filter(e => e.outcome === 'pass').length, rev.length), transfer: count(trans.length, m.evidence.length, '근거 없음'),
      self_correction: ratio(Math.min(fixed.length, found.length), found.length), independence: ratio(evs.filter(independent).length, evs.length)
    };
  }
  function glyph(state, cov = 0, review = false, size = 22) {
    const c = 2 * Math.PI * 10;
    return `<svg class="glyph" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><circle class="g-track${state === 'unknown' ? ' g-dashed' : ''}" cx="12" cy="12" r="10"/>` + (cov ? `<circle class="g-arc" cx="12" cy="12" r="10" stroke-dasharray="${cov * c} ${c}" transform="rotate(-90 12 12)"/>` : '') +
      (state === 'misconception' ? '<path class="g-hazard" d="M8 8l8 8M16 8l-8 8"/>' : state === 'unknown' ? '' : `<circle class="g-${state}" cx="12" cy="12" r="6.4"/>`) + (review ? '<path class="g-flag" d="M17 0h7v7z"/>' : '') + '</svg>';
  }
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const scoreText = s => s.score != null ? Math.round(s.score) + (s.coverage < .6 ? ' (잠정)' : '') : s.provisional != null ? '종합 없음' : '미확인';
  const pct = v => v == null ? '미확인' : Math.round(v * 100) + '%';
  const api = { load, make, stateAt, metrics, glyph, esc, scoreText, pct, T, localDay, ORDER, STATE, NAMES, LEVELS };
  if (typeof module !== 'undefined') module.exports = api; else root.EP = api;
})(typeof window !== 'undefined' ? window : globalThis);
