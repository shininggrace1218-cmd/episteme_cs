(() => {
  'use strict';
  const $ = s => document.querySelector(s), norm = s => (s || '').normalize('NFKC').toLowerCase();
  const tf = $('#t-find');
  if (tf) {
    const li = [...document.querySelectorAll('.tree li[data-name]')], det = [...document.querySelectorAll('.tree details')];
    $('#t-open').onclick = () => det.forEach(d => d.open = true); $('#t-close').onclick = () => det.forEach(d => d.open = false);
    tf.oninput = () => { const q = norm(tf.value.trim()); let first = null, names = new Set(); li.forEach(l => { const hit = q && norm(l.dataset.name).includes(q); l.classList.toggle('hit', !!hit); if (hit) { names.add(l.dataset.name); first ||= l; let p = l.parentElement; while (p) { if (p.tagName === 'DETAILS') p.open = true; p = p.parentElement; } } }); $('#t-status').textContent = !q ? '' : names.size ? `${names.size}개 개념을 찾았습니다. Enter를 누르면 첫 결과로 갑니다.` : '맞는 개념이 없습니다.'; };
    tf.onkeydown = e => { if (e.key === 'Enter') { const h = $('.tree .hit'); if (h) { h.scrollIntoView({ block: 'center' }); h.querySelector('a').focus({ preventScroll: true }); } } };
  }
  const jf = $('#j-find');
  if (jf) { const li = [...document.querySelectorAll('.journal li')], run = () => { const q = norm(jf.value.trim()), k = $('#j-kind').value, m = $('#j-month').value; let n = 0; li.forEach(l => { l.hidden = !((!q || norm(l.dataset.text).includes(q)) && (!k || l.dataset.kind === k) && (!m || l.dataset.month === m)); n += !l.hidden; }); $('#j-status').textContent = n ? `${n}개 글` : '조건에 맞는 글이 없습니다.'; }; ['#j-find', '#j-kind', '#j-month'].forEach(s => $(s).addEventListener('input', run)); }
})();
