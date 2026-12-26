(async () => {
  'use strict';
  const $ = s => document.querySelector(s), root = document.body.dataset.root;
  const G = { questions: ['question', 'gap_discovered', 'breakthrough', 'conceptual_connection'], ability: ['independent_explanation', 'misconception_detected', 'misconception_corrected', 'application', 'transfer', 'review', 'forgetting_observed', 'reassessment', 'project_milestone', 'assessment_superseded'] };
  const items = [...document.querySelectorAll('.ev')], months = [...document.querySelectorAll('.month')];
  document.querySelectorAll('[data-group]').forEach(b => b.onclick = () => {
    document.querySelectorAll('[data-group]').forEach(x => x.setAttribute('aria-pressed', x === b)); const g = G[b.dataset.group]; let n = 0;
    items.forEach(i => { i.hidden = !!g && !g.includes(i.dataset.type); n += !i.hidden; });
    months.forEach(m => { let e = m.nextElementSibling, any = false; while (e && !e.classList.contains('month')) { any ||= !e.hidden; e = e.nextElementSibling; } m.hidden = !any; });
    $('#s-status').textContent = n ? `${n}개 사건` : '이 종류의 사건은 아직 없습니다.';
  });
  let M; try { M = await EP.load(root); } catch (e) { $('#s-out').textContent = '자료를 불러오지 못했습니다. 새로 고쳐 주세요.'; return; }
  const d = $('#s-date'); d.value = d.max = EP.localDay(Date.now());
  const render = () => {
    if (!d.value) return; const rows = M.nodes.map(n => ({ n, s: EP.stateAt(M, n.id, d.value, $('#s-basis').value) })), known = rows.filter(r => r.s.level !== 'U');
    const by = Object.keys(EP.NAMES).map(k => [k, rows.filter(r => r.s.state === k).length]).filter(x => x[1]);
    $('#s-out').innerHTML = `<p>${by.map(([k, c]) => `${EP.glyph(k, k === 'unknown' ? 0 : .6)} ${EP.NAMES[k]} ${c}개`).join(' &nbsp; ')}</p>` + (known.length ? `<ul class="rows">${known.map(r => `<li><a class="cl" href="${root}concepts/${r.n.slug}/">${EP.glyph(r.s.state, r.s.coverage)}<span>${EP.esc(r.n.title)}</span></a><span class="val">${r.s.level} ${EP.scoreText(r.s)}</span><time>${r.s.last ? r.s.last.slice(0, 10) : ''}</time></li>`).join('')}</ul>` : '<p class="empty">이 날짜에는 아직 확인한 개념이 없었습니다.</p>');
  };
  d.oninput = render; $('#s-basis').oninput = render; render();
})();
