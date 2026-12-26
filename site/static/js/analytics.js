(async () => {
  'use strict';
  const $ = s => document.querySelector(s), root = document.body.dataset.root, { esc, NAMES, T, localDay } = EP, defs = JSON.parse($('#n-defs').textContent);
  let M; try { M = await EP.load(root); } catch (e) { $('#n-states').textContent = '자료를 불러오지 못했습니다. 새로 고쳐 주세요.'; return; }
  const title = Object.fromEntries(M.nodes.map(n => [n.id, n])), DOM = Object.fromEntries([...$('#n-domain').options].map(o => [o.value, o.textContent])), today = localDay(Date.now());
  $('#n-start').max = $('#n-end').max = today;
  const empty = t => `<p class="empty">${t}</p>`;
  function render() {
    const f = { domain: $('#n-domain').value, start: $('#n-start').value, end: $('#n-end').value };
    if (f.start && f.end && f.start > f.end) { $('#n-metrics tbody').innerHTML = '<tr><td colspan="4">시작일이 기준일보다 늦습니다. 날짜를 바꿔 주세요.</td></tr>'; return; }
    $('#n-asof').textContent = f.end ? `${f.end}의` : '현재';
    const ns = M.nodes.filter(n => !f.domain || n.domain === f.domain), lo = f.start ? T(f.start) : -Infinity, hi = f.end ? T(f.end + 'T23:59:59+09:00') : Infinity;
    const groups = [...new Set(ns.map(n => n.domain))];
    $('#n-states').innerHTML = groups.map(d => { const g = ns.filter(n => n.domain === d), c = {}; g.forEach(n => { const s = EP.stateAt(M, n.id, f.end).state; c[s] = (c[s] || 0) + 1; });
      return `<div class="stack"><span>${esc(DOM[d] || d)}</span><span class="segs" role="img" aria-label="${Object.keys(NAMES).filter(k => c[k]).map(k => `${NAMES[k]} ${c[k]}개`).join(', ')}">${Object.keys(NAMES).filter(k => c[k]).map(k => `<i class="s-${k}" style="flex:${c[k]}" data-tip="${NAMES[k]} ${c[k]}개 / ${g.length}개"></i>`).join('')}</span><span class="n">${g.length}개</span></div>`; }).join('') + `<details><summary>표로 보기</summary><div class="table-wrap"><table><thead><tr><th>분야</th>${Object.values(NAMES).map(n => `<th>${n}</th>`).join('')}</tr></thead><tbody>${groups.map(d => `<tr><td>${esc(DOM[d] || d)}</td>${Object.keys(NAMES).map(k => `<td>${ns.filter(n => n.domain === d && EP.stateAt(M, n.id, f.end).state === k).length}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
    lines(ns, lo, hi);
    const m = EP.metrics(M, f);
    $('#n-metrics tbody').innerHTML = Object.entries(defs).map(([k, [label, def]]) => { const v = m[k], show = v.value == null ? `<span class="sub">${esc(v.why)}</span>` : `<strong>${v.ratio ? Math.round(v.value * 100) + '%' : v.value}</strong>`; const calc = v.ratio || k === 'breadth' ? `${v.numerator} / ${v.denominator}` : k === 'speed' ? `단계 상승 ${v.numerator}회` : '-'; return `<tr data-metric="${k}"><td>${label}</td><td>${show}</td><td>${calc}</td><td>${def}</td></tr>`; }).join('');
    const ch = ns.flatMap(n => (M.points[n.id] || []).filter(p => T(p.assessed_at) >= lo && T(p.assessed_at) <= hi).map(p => ({ at: p.assessed_at, n, p }))).concat(M.fixes.filter(x => title[x.concept_id] && ns.includes(title[x.concept_id]) && T(x.recorded_at) >= lo && T(x.recorded_at) <= hi).map(x => ({ at: x.recorded_at, n: title[x.concept_id], x }))).sort((a, b) => T(b.at) - T(a.at));
    $('#n-changes').innerHTML = ch.length ? `<div class="table-wrap"><table><thead><tr><th>날짜</th><th>개념</th><th>변화</th><th>이후 단계</th></tr></thead><tbody>${ch.slice(0, 100).map(c => `<tr><td>${c.at.slice(0, 10)}</td><td><a href="${root}concepts/${c.n.slug}/">${esc(c.n.title)}</a></td><td>${c.x ? (c.x.action === 'supersede' ? '평가 정정' : '평가 거절') : c.p.delta == null ? '종합 점수 없음 또는 첫 평가' : `<span class="${c.p.delta < 0 ? 'down' : 'up'}">${c.p.delta < 0 ? '하락' : c.p.delta > 0 ? '상승' : '유지'} ${Math.abs(c.p.delta)}</span>${c.p.comparable_with_previous ? '' : ' <span class="sub">평가 항목이 달라 직접 비교하기 어려움</span>'}`}</td><td>${c.p ? c.p.level + ' ' + EP.LEVELS[c.p.level] : '-'}</td></tr>`).join('')}</tbody></table></div>` : empty('이 기간에는 공개한 평가가 없습니다.');
    const ids = new Set(ns.map(n => n.id)), ev = M.evidence.filter(e => T(e.occurred_at) >= lo && T(e.occurred_at) <= hi && e.concept_ids.some(c => ids.has(c))), A = { none: '도움 없음', hint: '힌트만 받음', guided: '단계별 안내', substantial: 'AI가 상당 부분 수행', full: 'AI가 대부분 수행', unknown: '미확인' }, mx = Math.max(1, ...Object.keys(A).map(k => ev.filter(e => e.ai_assistance === k).length));
    $('#n-assist').innerHTML = ev.length ? `<p class="sub">공개한 근거 ${ev.length}개를 도움 정도로 나눈 수입니다. 위의 두 줄만 독립 수행으로 봅니다.</p><ul class="dims">${Object.entries(A).map(([k, n]) => { const c = ev.filter(e => e.ai_assistance === k).length; return `<li><span>${n}</span><span class="bar"><i style="width:${c / mx * 100}%"></i></span><span class="val">${c}</span></li>`; }).join('')}</ul>` : empty('이 기간에는 공개한 근거가 없습니다.');
  }
  function lines(ns, lo, hi) {
    const S = ns.map(n => ({ n, p: (M.points[n.id] || []).filter(p => p.score != null && T(p.assessed_at) >= lo && T(p.assessed_at) <= hi) })).filter(s => s.p.length), out = $('#n-lines');
    if (!S.length) { out.innerHTML = empty('종합 점수를 낼 만큼 확인한 개념이 아직 없습니다. 확인 범위가 35% 이상이면 여기에 선으로 나타납니다.'); return; }
    S.sort((a, b) => b.p.length - a.p.length); const top = S.slice(0, 12), ts = top.flatMap(s => s.p.map(p => T(p.assessed_at))), t0 = Math.min(...ts), t1 = Math.max(...ts), W = 900, H = 320, L = 36, R = 150, Tp = 14, B = 30;
    const X = t => t1 === t0 ? (L + W - R) / 2 : L + (t - t0) / (t1 - t0) * (W - L - R), Y = v => Tp + (100 - v) / 100 * (H - Tp - B);
    let s = [0, 25, 50, 75, 100].map(v => `<line class="grid" x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}"/><text class="tick" x="${L - 8}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join('');
    for (const g of top) { for (let i = 1; i < g.p.length; i++) { const a = g.p[i - 1], b = g.p[i]; s += `<line class="series${b.comparable_with_previous ? '' : ' loose'}" x1="${X(T(a.assessed_at))}" y1="${Y(a.score)}" x2="${X(T(b.assessed_at))}" y2="${Y(b.score)}"/>`; } for (const p of g.p) s += `<g class="pt" tabindex="0" data-tip="${esc(g.n.title)} ${p.assessed_at.slice(0, 10)}: ${Math.round(p.score)}, ${p.level}, 확인 범위 ${EP.pct(p.coverage)}"><circle class="hit" cx="${X(T(p.assessed_at))}" cy="${Y(p.score)}" r="14"/><circle class="dot" cx="${X(T(p.assessed_at))}" cy="${Y(p.score)}" r="5"/></g>`; }
    const lab = top.map(g => ({ t: g.n.title, y: Y(g.p[g.p.length - 1].score), x: X(T(g.p[g.p.length - 1].assessed_at)) })).sort((a, b) => a.y - b.y); let last = -99;
    for (const l of lab) { const y = Math.max(l.y, last + 17); last = y; s += `<line class="grid" x1="${l.x + 8}" y1="${l.y}" x2="${W - R + 12}" y2="${y}"/><text x="${W - R + 16}" y="${y + 4}">${esc(l.t.length > 11 ? l.t.slice(0, 10) + '…' : l.t)}</text>`; }
    s += `<text class="tick" x="${X(t0)}" y="${H - 8}" text-anchor="${t1 === t0 ? 'middle' : 'start'}">${localDay(t0)}</text>` + (t1 !== t0 ? `<text class="tick" x="${X(t1)}" y="${H - 8}" text-anchor="end">${localDay(t1)}</text>` : '');
    out.innerHTML = `<div class="table-wrap"><svg class="chart" style="min-width:560px" viewBox="0 0 ${W} ${H}" role="img" aria-label="개념별 AI 추정 이해도 변화">${s}</svg></div><p class="sub">점선은 평가한 항목이 달라진 구간입니다.${S.length > 12 ? ` 평가가 많은 12개만 그렸습니다. 분야를 고르면 나머지를 볼 수 있습니다.` : ''}</p>`;
  }
  ['#n-domain', '#n-start', '#n-end'].forEach(i => $(i).addEventListener('input', render));
  $('#n-reset').onclick = () => { $('#n-start').value = $('#n-end').value = ''; render(); };
  render();
})();
