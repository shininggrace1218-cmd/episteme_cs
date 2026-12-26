(async () => {
  'use strict';
  const host = document.querySelector('[data-atlas]'), hero = host.dataset.atlas === 'hero', root = document.body.dataset.root;
  const $ = s => document.querySelector(s), { esc, NAMES, LEVELS } = EP;
  const canvas = host.querySelector('canvas'), ctx = canvas.getContext('2d'), note = $('#a-note');
  let M;
  try { M = await EP.load(root); } catch (e) { (note || host).textContent = '지도를 불러오지 못했습니다. 연결을 확인하고 새로 고쳐 주세요. 지식 트리에서도 같은 내용을 볼 수 있습니다.'; return; }
  await document.fonts?.ready;

  // ---- 자료 ----
  const DOMAIN = Object.fromEntries([...document.querySelectorAll('#a-domain option')].map(o => [o.value, o.textContent]));
  const KO = { 'computer-systems': '컴퓨터 시스템', 'data-systems': '데이터 시스템', 'web-networking': '웹과 네트워크', 'software-engineering': '배포와 소프트웨어 공학' };
  const info = Object.fromEntries(M.index.map(c => [c.id, c]));
  const nodes = M.nodes.map(n => ({ ...n, cur: null, near: new Set(), pre: [], deps: 0, links: 0 })), byId = Object.fromEntries(nodes.map(n => [n.id, n])), bySlug = Object.fromEntries(nodes.map(n => [n.slug, n]));
  const links = M.edges.filter(e => byId[e.source_id] && byId[e.target_id]).map(e => ({ ...e, source: e.source_id, target: e.target_id }));
  for (const l of links) { const a = byId[l.source_id], b = byId[l.target_id]; a.near.add(b.id); b.near.add(a.id); a.links++; b.links++; if (l.relation_type === 'prerequisite_of') { b.pre.push(a.id); a.deps++; } }
  const F = { states: new Set(Object.keys(NAMES)), domain: '', rel: '', conf: 0, ver: '', review: false, gap: false, iso: false, size: 'deps', date: '', local: null, depth: 1, all: nodes.length <= 400 };
  const now = () => F.date ? EP.T(F.date + 'T23:59:59+09:00') : Date.now();
  function refresh() {
    for (const n of nodes) {
      const s = EP.stateAt(M, n.id, F.date);
      if (!F.date && n.assessment.level !== 'U') { s.level = n.assessment.level; s.state = EP.STATE[s.level]; }
      n.cur = s; n.review = !!(s.last && n.assessment.review_due && (F.date ? EP.T(s.last) + 14 * 864e5 : EP.T(n.assessment.review_due)) <= now());
    }
    for (const n of nodes) n.gap = n.pre.some(p => ['unknown', 'misconception'].includes(byId[p].cur.state)) && !['unknown', 'misconception'].includes(n.cur.state);
  }
  refresh();
  const radius = n => hero ? 9 : F.size === 'same' ? 11 : 8 + Math.min(14, 3.2 * Math.sqrt(F.size === 'deps' ? n.deps : n.links));

  // ---- 배치: 분야별로 모으고 관계로 당긴다 ----
  const doms = [...new Set(nodes.map(n => n.domain))], R = Math.max(130, 26 * Math.sqrt(nodes.length)), asp = Math.max(.5, Math.min(1.7, Math.sqrt((canvas.clientWidth || 4) / (canvas.clientHeight || 3)) * 1.15));
  const center = Object.fromEntries(doms.map((d, i) => { const a = i / doms.length * 2 * Math.PI - Math.PI * .75; return [d, doms.length > 1 ? [Math.cos(a) * R * asp, Math.sin(a) * R / asp] : [0, 0]]; }));
  nodes.forEach((n, i) => { const [x, y] = center[n.domain], a = i * 2.4; n.x = x + Math.cos(a) * (20 + i % 40); n.y = y + Math.sin(a) * (20 + i % 40); });
  let order = [...nodes].sort((a, b) => b.links - a.links), pool = F.all ? nodes : order.slice(0, 300);
  let sim;
  function layout(set, ticks) {
    const ids = new Set(set.map(n => n.id));
    sim?.stop();
    sim = d3.forceSimulation(set).alphaDecay(.03).force('link', d3.forceLink(links.filter(l => ids.has(l.source_id) && ids.has(l.target_id))).id(n => n.id).distance(l => byId[l.source_id].domain === byId[l.target_id].domain ? 52 : 110).strength(.18))
      .force('charge', d3.forceManyBody().strength(set.length > 800 ? -60 : -210).distanceMax(420).theta(.95)).force('collide', d3.forceCollide(n => hero ? 24 : 27).iterations(set.length > 800 ? 1 : 2))
      .force('x', d3.forceX(n => center[n.domain][0]).strength(asp < 1 ? .15 : .09)).force('y', d3.forceY(n => center[n.domain][1]).strength(asp < 1 ? .08 : .11)).stop();
    const t0 = performance.now();
    for (let i = 0; i < ticks && performance.now() - t0 < 1500; i++) sim.tick();
  }
  layout(pool, pool.length > 800 ? 90 : 220);

  // ---- 보이는 것 ----
  let vis = new Set(), seen = [], shownLocal = null;
  /** 주변 보기에서는 고른 개념을 가운데 두고 단계별 고리에 놓는다. 전체 지도로 돌아가면 원래 자리로 간다. */
  function arrange(set) {
    const key = F.local ? F.local + F.depth : null;
    if (key === shownLocal) return;
    if (shownLocal) for (const n of nodes) if (n.gx !== undefined) { n.x = n.gx; n.y = n.gy; delete n.gx; delete n.gy; }
    shownLocal = key;
    if (!key) return;
    for (const n of set) { n.gx = n.x; n.gy = n.y; }
    const c = byId[F.local], dist = { [c.id]: 0 }, rings = [[c]]; let edge = [c];
    while (edge.length) { const next = []; for (const a of edge) for (const k of a.near) if (dist[k] === undefined && set.includes(byId[k])) { dist[k] = dist[a.id] + 1; next.push(byId[k]); } if (next.length) rings.push(next); edge = next; }
    let r = 0;
    rings.slice(1).forEach(ring => { r = Math.max(r + 120, ring.length * 62 / (2 * Math.PI)); ring.sort((a, b) => Math.atan2(a.gy - c.gy, a.gx - c.gx) - Math.atan2(b.gy - c.gy, b.gx - c.gx)).forEach((n, i) => { const a = i / ring.length * 2 * Math.PI - Math.PI / 2; n.x = c.gx + Math.cos(a) * r * 1.25; n.y = c.gy + Math.sin(a) * r; }); });
  }
  function filter() {
    let set = pool;
    if (F.local) {
      const keep = new Set([F.local]); let edge = [F.local];
      for (let i = 0; i < F.depth; i++) { const next = []; for (const id of edge) for (const k of byId[id].near) if (!keep.has(k)) { keep.add(k); next.push(k); } edge = next; }
      set = nodes.filter(n => keep.has(n.id));
      const fresh = set.filter(n => !pool.includes(n)); if (fresh.length) { pool = pool.concat(fresh); layout(pool, 60); }
    }
    if (!hero) arrange(set);
    seen = set.filter(n => (n.id === F.local) || F.states.has(n.cur.state) && (!F.domain || n.domain === F.domain) && (!F.conf || (n.cur.confidence || 0) * 100 >= F.conf) && (!F.review || n.review) && (!F.iso || !n.links) &&
      (!F.ver || (F.ver === 'none' ? !n.cur.count : F.ver === 'human' ? n.cur.human : n.cur.count > 0)) && (!F.rel || links.some(l => l.relation_type === F.rel && (l.source_id === n.id || l.target_id === n.id))));
    vis = new Set(seen.map(n => n.id));
    if (hero) return;
    const by = {}; nodes.forEach(n => by[n.cur.state] = (by[n.cur.state] || 0) + 1);
    document.querySelectorAll('.chip').forEach(c => c.querySelector('.n').textContent = by[c.dataset.state] || 0);
    const msg = []; if (F.local) msg.push(`'${byId[F.local].title}' 주변 ${F.depth}단계`); if (!F.all && !F.local) msg.push(`관계가 많은 ${pool.length}개만 먼저 그렸습니다. 검색하거나 분야를 고르면 나머지도 보입니다`);
    if (!seen.length) msg.push('조건에 맞는 개념이 없습니다. 필터를 줄여 보세요'); else if (seen.length < nodes.length || F.date) msg.push(`${nodes.length}개 가운데 ${seen.length}개 표시` + (F.date ? `, ${F.date} 기준` : ''));
    note.textContent = msg.join('. '); table();
  }

  // ---- 그리기 ----
  const V = { x: 0, y: 0, k: 1 }; let W = 0, H = 0, sel = null, hot = null, css = {}, queued = false;
  const colors = () => { const g = getComputedStyle(document.documentElement); for (const k of ['paper', 'ink', 'ink-2', 'line', 'line-2', 'accent', 'hazard', 'water', 'd-unknown', 'd-learning', 'd-understood', 'd-applied', 'd-mastered']) css[k] = g.getPropertyValue('--' + k).trim(); };
  const draw = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; paint(); }); } };
  function paint() {
    const dpr = Math.min(2, devicePixelRatio || 1), w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    W = w; H = h; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    ctx.setTransform(dpr * V.k, 0, 0, dpr * V.k, dpr * (w / 2 + V.x), dpr * (h / 2 + V.y));
    const water = { learning: .16, understood: .26, applied: .38, mastered: .5 };
    for (const n of seen) { const a = water[n.cur.state]; if (!a) continue; const g = ctx.createRadialGradient(n.x, n.y, 4, n.x, n.y, 70); g.addColorStop(0, `rgba(${css.water},${a})`); g.addColorStop(1, `rgba(${css.water},0)`); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(n.x, n.y, 70, 0, 7); ctx.fill(); }
    const boxes = [];
    const domainNames = () => { if (!F.local) for (const d of doms) { const g = seen.filter(n => n.domain === d); if (g.length < 3) continue; const top = Math.min(...g.map(n => n.y)), cx = g.reduce((s, n) => s + n.x, 0) / g.length; const size = Math.max(13, Math.min(hero ? 19 : 23, 22 * V.k)) / V.k, name = DOMAIN[d] || KO[d] || d, y = top - 26 - size * .2; ctx.font = `600 ${size}px Hahmlet, serif`; ctx.textAlign = 'center'; const tw = ctx.measureText(name).width; boxes.push([cx - tw / 2, y - size, cx + tw / 2, y + size * .2]); ctx.lineWidth = 5 / V.k; ctx.lineJoin = 'round'; ctx.strokeStyle = css.paper; ctx.strokeText(name, cx, y); ctx.fillStyle = css['ink-2']; ctx.fillText(name, cx, y); } };
    const focus = sel || hot, fid = focus?.id;
    for (const l of links) {
      if (!vis.has(l.source_id) || !vis.has(l.target_id) || (F.rel && l.relation_type !== F.rel)) continue;
      const a = byId[l.source_id], b = byId[l.target_id], on = fid && (l.source_id === fid || l.target_id === fid);
      ctx.strokeStyle = on ? css.ink : css.line; ctx.globalAlpha = fid && !on ? .35 : 1; ctx.lineWidth = on ? 1.6 : 1; ctx.setLineDash(l.relation_type === 'prerequisite_of' ? [] : [4, 4]);
      const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1, r1 = radius(a) + 2, r2 = radius(b) + 3, x2 = b.x - dx / len * r2, y2 = b.y - dy / len * r2;
      ctx.beginPath(); ctx.moveTo(a.x + dx / len * r1, a.y + dy / len * r1); ctx.lineTo(x2, y2); ctx.stroke(); ctx.setLineDash([]);
      if (l.direction !== 'none' && (on || V.k > .7)) { const t = Math.atan2(dy, dx), s = on ? 7 : 5; ctx.fillStyle = ctx.strokeStyle; ctx.beginPath(); ctx.moveTo(x2, y2); ctx.lineTo(x2 - s * Math.cos(t - .45), y2 - s * Math.sin(t - .45)); ctx.lineTo(x2 - s * Math.cos(t + .45), y2 - s * Math.sin(t + .45)); ctx.fill(); }
      if (on && !hero && V.k > .6) { ctx.font = `${12 / V.k}px "IBM Plex Sans KR", sans-serif`; ctx.textAlign = 'center'; const t = M.relations[l.relation_type].ko, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, tw = ctx.measureText(t).width; ctx.fillStyle = css.paper; ctx.fillRect(mx - tw / 2 - 3 / V.k, my - 9 / V.k, tw + 6 / V.k, 16 / V.k); ctx.fillStyle = css['ink-2']; ctx.fillText(t, mx, my + 4 / V.k); }
      ctx.globalAlpha = 1;
    }
    domainNames();
    for (const n of seen) {
      const r = radius(n), dim = fid && n.id !== fid && !byId[fid].near.has(n.id); ctx.globalAlpha = dim ? .35 : 1;
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 7); ctx.fillStyle = css.paper; ctx.fill(); ctx.lineWidth = 1.5;
      if (n.cur.state === 'unknown') { ctx.setLineDash([3, 3]); ctx.strokeStyle = css['d-unknown']; } else ctx.strokeStyle = css.line; ctx.stroke(); ctx.setLineDash([]);
      if (n.cur.coverage) { ctx.beginPath(); ctx.arc(n.x, n.y, r, -Math.PI / 2, -Math.PI / 2 + n.cur.coverage * 2 * Math.PI); ctx.strokeStyle = css.ink; ctx.lineWidth = 2.4; ctx.stroke(); }
      if (n.cur.state === 'misconception') { const s = r * .4; ctx.strokeStyle = css.hazard; ctx.lineWidth = 2.6; ctx.beginPath(); ctx.moveTo(n.x - s, n.y - s); ctx.lineTo(n.x + s, n.y + s); ctx.moveTo(n.x + s, n.y - s); ctx.lineTo(n.x - s, n.y + s); ctx.stroke(); }
      else if (n.cur.state !== 'unknown') { ctx.beginPath(); ctx.arc(n.x, n.y, r * .62, 0, 7); ctx.fillStyle = css['d-' + n.cur.state]; ctx.fill(); }
      if (n.review) { ctx.fillStyle = css.accent; ctx.beginPath(); ctx.moveTo(n.x + r * .5, n.y - r * 1.1); ctx.lineTo(n.x + r * 1.15, n.y - r * 1.1); ctx.lineTo(n.x + r * 1.15, n.y - r * .45); ctx.fill(); }
      if (F.gap && n.gap) { ctx.strokeStyle = css.accent; ctx.lineWidth = 2; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.arc(n.x, n.y, r + 5, 0, 7); ctx.stroke(); ctx.setLineDash([]); }
      if (n === sel) { ctx.strokeStyle = css.accent; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(n.x, n.y, r + 5, 0, 7); ctx.stroke(); }
    }
    // 이름표: 중요한 것부터, 겹치면 생략
    const fs = Math.max(12, Math.min(15, 13 * Math.sqrt(V.k))) / V.k; ctx.font = `${fs}px "IBM Plex Sans KR", sans-serif`; ctx.textAlign = 'center';
    const rank = n => (n === sel ? 1e4 : 0) + (n === hot ? 9e3 : 0) + (fid && byId[fid].near.has(n.id) ? 1e3 : 0) + n.links;
    for (const n of [...seen].sort((a, b) => rank(b) - rank(a))) {
      const tw = ctx.measureText(n.title).width, r = radius(n), b = [n.x - tw / 2, n.y + r + 3 / V.k, n.x + tw / 2, n.y + r + fs * 1.3 + 3 / V.k];
      const sx = b[0] * V.k + W / 2 + V.x, sy = b[1] * V.k + H / 2 + V.y; if (sx > W || sy > H || sx + tw * V.k < 0 || sy < -20) continue;
      if (n !== sel && n !== hot && seen.length < 500 && seen.some(o => o !== n && o.x + radius(o) > b[0] && o.x - radius(o) < b[2] && o.y + radius(o) > b[1] && o.y - radius(o) < b[3])) continue;
      if (boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1])) continue; boxes.push(b);
      ctx.globalAlpha = fid && n.id !== fid && !byId[fid].near.has(n.id) ? .4 : 1; ctx.lineWidth = 3.5 / V.k; ctx.strokeStyle = css.paper; ctx.lineJoin = 'round'; ctx.strokeText(n.title, n.x, b[1] + fs); ctx.fillStyle = css.ink; ctx.fillText(n.title, n.x, b[1] + fs);
    }
    ctx.globalAlpha = 1;
  }
  function fit() {
    if (!seen.length) return; W = canvas.clientWidth; H = canvas.clientHeight;
    const xs = seen.map(n => n.x), ys = seen.map(n => n.y), x0 = Math.min(...xs) - 50, x1 = Math.max(...xs) + 50, y0 = Math.min(...ys) - (F.local ? 40 : 65), y1 = Math.max(...ys) + 45;
    const side = !hero && W > 700 && !$('#detail').hidden ? 360 : 0;
    V.k = Math.min(1.8, Math.max(.05, Math.min((W - side) / (x1 - x0), H / (y1 - y0)))); V.x = -(x0 + x1) / 2 * V.k - side / 2; V.y = -(y0 + y1) / 2 * V.k; draw();
  }
  const zoom = (f, cx = W / 2, cy = H / 2) => { const k = Math.min(5, Math.max(.05, V.k * f)), r = k / V.k; V.x = (cx - W / 2) * (1 - r) + V.x * r; V.y = (cy - H / 2) * (1 - r) + V.y * r; V.k = k; draw(); };
  const hitAt = (px, py, pad) => { const x = (px - W / 2 - V.x) / V.k, y = (py - H / 2 - V.y) / V.k; let best = null, bd = 1e9; for (const n of seen) { const d = Math.hypot(n.x - x, n.y - y), lim = radius(n) + pad / V.k; if (d < lim && d < bd) { best = n; bd = d; } } return best; };

  colors(); filter(); fit(); addEventListener('themechange', () => { colors(); draw(); }); matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { colors(); draw(); });
  new ResizeObserver(() => { if (canvas.clientWidth !== W || canvas.clientHeight !== H) fit(); }).observe(canvas);
  document.fonts?.load('600 20px Hahmlet', '컴퓨터 시스템').then(draw); document.fonts?.load('13px "IBM Plex Sans KR"', nodes.slice(0, 80).map(n => n.title).join('')).then(draw);
  if (hero) { canvas.style.cursor = 'pointer'; canvas.onclick = e => { const r = canvas.getBoundingClientRect(), n = hitAt(e.clientX - r.left, e.clientY - r.top, 10); location.href = n ? `${root}concepts/${n.slug}/` : root + 'atlas/'; }; canvas.onpointermove = e => { const r = canvas.getBoundingClientRect(), n = hitAt(e.clientX - r.left, e.clientY - r.top, 6); if (n !== hot) { hot = n; draw(); } }; canvas.onpointerleave = () => { hot = null; draw(); }; return; }

  // ---- 조작 ----
  const pts = new Map(); let moved = 0, pinch = 0, drag = null;
  const pos = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, pos(e)); moved = 0; drag = pts.size === 1 && e.pointerType === 'mouse' ? hitAt(...pos(e), 3) : null; };
  canvas.onpointermove = e => {
    const p = pos(e), o = pts.get(e.pointerId);
    if (!o) { const n = hitAt(...p, 4); if (n !== hot) { hot = n; canvas.style.cursor = n ? 'pointer' : ''; draw(); } return; }
    if (pts.size === 2) { const other = [...pts].find(([k]) => k !== e.pointerId)[1], d = Math.hypot(p[0] - other[0], p[1] - other[1]); if (pinch) zoom(d / pinch, (p[0] + other[0]) / 2, (p[1] + other[1]) / 2); pinch = d; moved = 99; }
    else { const dx = p[0] - o[0], dy = p[1] - o[1]; moved += Math.abs(dx) + Math.abs(dy); if (drag && moved > 4) { drag.x += dx / V.k; drag.y += dy / V.k; } else if (!drag) { V.x += dx; V.y += dy; } draw(); }
    pts.set(e.pointerId, p);
  };
  const up = e => { if (pts.has(e.pointerId) && moved < 6 && e.type === 'pointerup') select(hitAt(...pos(e), e.pointerType === 'mouse' ? 4 : 14)); pts.delete(e.pointerId); pinch = 0; drag = null; };
  canvas.onpointerup = up; canvas.onpointercancel = up; canvas.onpointerleave = () => { if (hot) { hot = null; draw(); } };
  canvas.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016)), ...pos(e)); }, { passive: false });
  canvas.ondblclick = e => { const n = hitAt(...pos(e), 4); if (n) location.href = `${root}concepts/${n.slug}/`; };
  canvas.onkeydown = e => {
    const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (dir) { e.preventDefault(); const from = sel || seen[0]; if (!sel) return select(from); let best = null, bs = 1e9; for (const n of seen) { const dx = n.x - from.x, dy = n.y - from.y, along = dx * dir[0] + dy * dir[1], off = Math.abs(dx * dir[1]) + Math.abs(dy * dir[0]); if (along > 1 && along + off * 2 < bs) { bs = along + off * 2; best = n; } } if (best) select(best, true); }
    else if (e.key === 'Enter' && sel) location.href = `${root}concepts/${sel.slug}/`; else if (e.key === 'Escape') select(null); else if (e.key === '+' || e.key === '=') zoom(1.25); else if (e.key === '-') zoom(.8);
  };
  document.querySelectorAll('[data-zoom]').forEach(b => b.onclick = () => b.dataset.zoom === 'fit' ? fit() : zoom(b.dataset.zoom === 'in' ? 1.35 : .74));

  const box = $('#detail');
  function select(n, center) {
    sel = n; box.hidden = !n; if (!n) return draw();
    if (center) { V.x = -n.x * V.k; V.y = -n.y * V.k; }
    const s = n.cur, miss = n.pre.filter(p => ['unknown', 'misconception'].includes(byId[p].cur.state));
    box.innerHTML = `<button type="button" class="close" aria-label="닫기">닫기</button><h2>${esc(n.title)}</h2><p class="sub">${esc(n.title_en || '')}</p><p>${esc(info[n.id].description)}</p>
<dl><dt>단계</dt><dd>${s.level} ${LEVELS[s.level]}</dd><dt>AI 추정 이해도</dt><dd>${EP.scoreText(s)}</dd><dt>확인 범위</dt><dd>${EP.pct(s.coverage)}</dd><dt>신뢰도</dt><dd>${EP.pct(s.confidence)}</dd><dt>마지막 검증</dt><dd>${s.last ? s.last.slice(0, 10) : '없음'}</dd><dt>공개 근거</dt><dd>${n.evidence_ids.length}개</dd>${n.review ? '<dt>복습</dt><dd>필요</dd>' : ''}</dl>
${miss.length ? `<p class="sub">먼저 확인할 선수 지식: ${miss.map(p => esc(byId[p].title)).join(', ')}</p>` : ''}
<div class="row"><a class="btn" href="${root}concepts/${n.slug}/">자세히 읽기</a><button type="button" class="local">${F.local === n.id ? '전체 지도로' : '주변만 보기'}</button></div>${F.local ? `<p><label class="check">연결 깊이 <select class="dep">${[1, 2, 3].map(i => `<option${i === F.depth ? ' selected' : ''}>${i}</option>`).join('')}</select></label></p>` : ''}`;
    box.querySelector('.close').onclick = () => { select(null); canvas.focus(); };
    box.querySelector('.local').onclick = () => { F.local = F.local === n.id ? null : n.id; filter(); select(n); fit(); };
    const dep = box.querySelector('.dep'); if (dep) dep.onchange = () => { F.depth = +dep.value; filter(); fit(); };
    draw();
  }
  const apply = () => { refresh(); if (F.domain && !F.all) { const add = nodes.filter(n => n.domain === F.domain && !pool.includes(n)); if (add.length) { pool = pool.concat(add); layout(pool, 60); } } filter(); if (sel && !vis.has(sel.id)) select(null); else if (sel) select(sel); draw(); };
  document.querySelectorAll('.chip').forEach(c => c.onclick = () => { const k = c.dataset.state, on = !F.states.has(k); on ? F.states.add(k) : F.states.delete(k); c.setAttribute('aria-pressed', on); apply(); });
  const bind = (id, key, get) => { $(id).addEventListener('input', e => { F[key] = get(e.target); if (id === '#a-conf') $('#a-conf-out').textContent = F.conf ? F.conf + '% 이상' : '제한 없음'; apply(); if (key === 'domain') fit(); }); };
  const val = t => t.value, chk = t => t.checked;
  bind('#a-domain', 'domain', val); bind('#a-rel', 'rel', val); bind('#a-conf', 'conf', t => +t.value); bind('#a-ver', 'ver', val); bind('#a-review', 'review', chk); bind('#a-gap', 'gap', chk); bind('#a-iso', 'iso', chk); bind('#a-size', 'size', val); bind('#a-date', 'date', val);
  $('#a-date').max = EP.localDay(Date.now());
  $('#a-reset').onclick = () => { $('#controls').reset(); Object.assign(F, { states: new Set(Object.keys(NAMES)), domain: '', rel: '', conf: 0, ver: '', review: false, gap: false, iso: false, size: 'deps', date: '', local: null }); $('#a-conf-out').textContent = '제한 없음'; document.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', true)); select(null); apply(); fit(); };
  $('#a-names').innerHTML = nodes.map(n => `<option value="${esc(n.title)}">${esc(n.title_en || '')}</option>`).join('');
  $('#a-find').oninput = e => { const q = e.target.value.trim().toLowerCase(); if (!q) return; const has = n => [n.title, n.title_en, ...info[n.id].aliases].some(t => (t || '').toLowerCase() === q), part = n => [n.title, n.title_en, ...info[n.id].aliases].some(t => (t || '').toLowerCase().includes(q)); const n = nodes.find(has) || nodes.find(part); if (!n) { note.textContent = '그런 이름의 개념이 없습니다.'; return; } if (!vis.has(n.id)) { if (!pool.includes(n)) { pool = pool.concat(n); layout(pool, 40); } F.states.add(n.cur.state); filter(); if (!vis.has(n.id)) { note.textContent = `'${n.title}'은(는) 지금 필터에서 숨겨져 있습니다.`; return; } } V.k = Math.max(V.k, 1.1); select(n, true); };
  function table() { $('#tableview tbody').innerHTML = seen.map(n => n).sort((a, b) => a.domain.localeCompare(b.domain) || a.title.localeCompare(b.title, 'ko')).map(n => `<tr><td><a class="cl" href="${root}concepts/${n.slug}/">${EP.glyph(n.cur.state, n.cur.coverage, n.review)}<span>${esc(n.title)}</span></a></td><td>${esc(DOMAIN[n.domain] || n.domain)}</td><td>${n.cur.level} ${LEVELS[n.cur.level]}</td><td>${EP.scoreText(n.cur)}</td><td>${EP.pct(n.cur.coverage)}</td><td>${EP.pct(n.cur.confidence)}</td><td>${n.cur.last ? n.cur.last.slice(0, 10) : '없음'}</td><td>${n.pre.map(p => esc(byId[p].title)).join(', ')}</td></tr>`).join(''); }
  document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => { const t = b.dataset.view === 'table'; document.querySelectorAll('[data-view]').forEach(x => x.setAttribute('aria-pressed', x === b)); $('#tableview').hidden = !t; $('#stage').hidden = t; box.hidden = t || !sel; $('#controls').classList.remove('open'); if (!t) draw(); });
  $('.filters-toggle').onclick = e => { const o = $('#controls').classList.toggle('open'); e.target.setAttribute('aria-expanded', o); e.target.textContent = o ? '지도 보기' : '필터'; };
  const q = new URLSearchParams(location.search), f = bySlug[q.get('focus')];
  if (f) { F.local = f.id; filter(); select(f); fit(); }
  window.__atlas = { get state() { return { visible: seen.length, total: nodes.length, selected: sel?.slug || null, local: F.local, k: V.k }; }, at: slug => { const n = bySlug[slug]; return [n.x * V.k + W / 2 + V.x, n.y * V.k + H / 2 + V.y]; } };
})();
