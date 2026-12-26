(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s), root = document.body.dataset.root;
  $('#theme').onclick = () => {
    const el = document.documentElement;
    const dark = el.dataset.theme ? el.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    el.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('episteme-theme', el.dataset.theme); } catch (e) { /* 저장이 막혀도 전환은 된다 */ }
    dispatchEvent(new Event('themechange'));
  };
  $('#menu').onclick = e => { const o = $('#nav').classList.toggle('open'); e.target.setAttribute('aria-expanded', o); };

  // 도움말 풍선
  const tip = $('#tip');
  const show = (el, x, y) => { tip.textContent = el.dataset.tip; tip.hidden = false; const r = tip.getBoundingClientRect(); tip.style.left = Math.max(8, Math.min(innerWidth - r.width - 8, x - r.width / 2)) + 'px'; tip.style.top = Math.max(8, y - r.height - 14) + 'px'; };
  document.addEventListener('pointermove', e => { const t = e.target.closest?.('[data-tip]'); if (t) show(t, e.clientX, e.clientY); else if (!document.activeElement?.dataset?.tip) tip.hidden = true; });
  document.addEventListener('focusin', e => { const t = e.target.closest('[data-tip]'); if (t) { const r = t.getBoundingClientRect(); show(t, r.left + r.width / 2, r.top); } else tip.hidden = true; });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') tip.hidden = true; });

  // 인쇄: 정답은 화면에서 펼친 상태 그대로 나온다
  document.querySelectorAll('[data-print]').forEach(b => b.onclick = () => print());
  const ans = $('#b-answers');
  if (ans) ans.onchange = () => document.querySelectorAll('details.callout.answer').forEach(d => d.open = ans.checked);

  // 검색
  const dlg = $('#search'), q = $('#q'), out = $('#search-results'), st = $('#search-status');
  let index = null;
  const norm = s => (s || '').normalize('NFKC').toLowerCase();
  const esc = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  $('#search-open').onclick = async () => {
    dlg.showModal(); q.focus();
    if (!index) {
      st.textContent = '검색 자료를 불러오는 중입니다.';
      try { const r = await fetch(root + 'assets/search_index.json'); if (!r.ok) throw 0; index = await r.json(); index.forEach(d => { d.nt = norm(d.t); d.na = norm(d.a); d.nx = norm(d.x); }); st.textContent = ''; run(); }
      catch (e) { st.textContent = '검색 자료를 불러오지 못했습니다. 연결을 확인하고 다시 열어 주세요.'; }
    }
  };
  document.addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) && !dlg.open) { e.preventDefault(); $('#search-open').click(); } });
  function run() {
    const terms = norm(q.value).split(/\s+/).filter(Boolean);
    if (!index || !terms.length) { out.innerHTML = ''; if (index) st.textContent = ''; return; }
    const hits = [];
    for (const d of index) {
      let s = 0, all = true;
      for (const w of terms) {
        const v = (d.nt === w ? 50 : 0) + (d.nt.includes(w) ? 20 : 0) + (d.na.includes(w) ? 12 : 0) + (d.nx.includes(w) ? 3 : 0);
        if (!v) { all = false; break; }
        s += v;
      }
      if (all) hits.push([s, d]);
    }
    hits.sort((a, b) => b[0] - a[0] || a[1].t.localeCompare(b[1].t, 'ko'));
    st.textContent = hits.length ? `${hits.length}개를 찾았습니다.` : '맞는 내용이 없습니다. 더 짧은 낱말로 찾아보세요.';
    out.innerHTML = hits.slice(0, 30).map(([, d]) => {
      const i = Math.max(0, d.nx.indexOf(terms[0]) - 30), sn = d.x.slice(i, i + 130);
      const hl = esc(sn).replace(new RegExp(terms.map(t => esc(t).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi'), m => `<mark>${m}</mark>`);
      return `<li><a href="${root}${esc(d.u)}">${esc(d.t)}</a> <span class="sub">${esc(d.k)}</span><p>${i ? '…' : ''}${hl}</p></li>`;
    }).join('');
  }
  q.oninput = run;
  out.onclick = e => { if (e.target.closest('a')) dlg.close(); };
})();
