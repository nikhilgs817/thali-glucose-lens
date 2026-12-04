// Desktop window: Today and Insights pages, the insulin and drinks panels, and Ask.
'use strict';
const { api, esc, D, fmt, dur, ago, TREND, toast } = PP;
let S = null, lastJSON = '', NOWD = new Date(), hideDone = false, period = 'day', lastSparkTs = null;
const $ = id => document.getElementById(id);
const INS = { Humalog: { kind: 'Fast acting', color: '#E7B400', cls: 'dose-h', open: false, units: 4, ago: 0 },
              Tresiba: { kind: 'Long acting, once a day', color: '#3D4B63', cls: 'dose-t', open: false, units: 20, ago: 0 } };

async function refresh(localOnly) {
  if (!localOnly) {
    try { S = await api('/api/state'); } catch (e) { $('barText').textContent = 'Can’t reach Plate & Pulse. Is it still running?'; return; }
  }
  if (!S) return;
  NOWD = D(S.now);
  renderLibre(); renderGlucose(); renderInsulin(); renderDrinks(); renderMeals();
  if (!$('page-insights').hidden && !localOnly) maybeInsights();
}

// ---------- Libre status ----------
function renderLibre() {
  const L = S.libre, pill = $('librePill'), g = S.glucose;
  const fresh = g && g.age_min <= 20;
  let cls = 'off', txt = 'Libre not set up', banner = '';
  if (L.status === 'ok' && fresh) { cls = 'ok'; txt = 'Libre connected'; }
  else if (L.status === 'ok') { cls = 'warn'; txt = 'Libre: no new reading'; banner = `Your last reading came in ${dur(g ? g.age_min : 0)} ago. Check that your phone's Libre app is running and online.`; }
  else if (L.status === 'connecting') { cls = 'working'; txt = 'Connecting to Libre'; }
  else if (L.status === 'error') { cls = 'warn'; txt = 'Libre: can’t sign in'; banner = `LibreLinkUp said: ${L.detail}. Meals and insulin still log, and glucose fills in once it connects.`; }
  else { banner = 'Glucose isn’t connected yet. Meals and insulin still log, and glucose fills in once LibreLinkUp connects.'; }
  pill.className = 'pill ' + cls; pill.innerHTML = `<i></i>${txt}`;
  $('libreBanner').hidden = !banner; $('libreText').textContent = banner;
}

// ---------- glucose strip ----------
function renderGlucose() {
  const g = S.glucose, svg = $('spark');
  if (!g) { $('nowVal').textContent = '--'; $('trendText').textContent = 'no reading yet'; svg.innerHTML = `<text x="320" y="58" text-anchor="middle">Your Libre readings show here once LibreLinkUp connects</text>`; return; }
  const W = 640, H = 110, L = 28, R = 10, T = 6, B = 20, t1 = NOWD.getTime(), t0 = t1 - 6 * 3600e3, lo = 50, hi = Math.max(250, ...g.points.map(p => p[1]));
  const x = t => L + (t - t0) / (t1 - t0) * (W - L - R), y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  let s = `<rect class="band" x="${L}" y="${y(180)}" width="${W - L - R}" height="${y(70) - y(180)}" rx="4"/>`;
  [70, 180].forEach(v => s += `<text x="${L - 6}" y="${y(v) + 3}" text-anchor="end">${v}</text>`);
  const first = new Date(t0); first.setMinutes(0, 0, 0); first.setHours(first.getHours() + 1);
  for (let t = first.getTime(); t <= t1; t += 2 * 3600e3) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${H - B}" y2="${H - B + 4}"/><text x="${x(t)}" y="${H - 4}" text-anchor="middle">${fmt(new Date(t))}</text>`;
  S.meals.forEach(m => { const t = D(m.at).getTime(); if (t >= t0 && t <= t1) s += `<line class="marker" x1="${x(t)}" x2="${x(t)}" y1="${T}" y2="${H - B}"/><text x="${x(t) + 4}" y="${T + 9}">${esc(m.slot)}</text>`; });
  S.doses.forEach(d => { const t = D(d.at).getTime(); if (t >= t0 && t <= t1) { const X = x(t), b = H - B; s += `<path class="${INS[d.insulin].cls}" d="M${X - 5} ${b} L${X + 5} ${b} L${X} ${b - 8} Z"/><text class="dose-label" x="${X}" y="${b - 11}" text-anchor="middle">${d.units}u</text>`; } });
  const pts = g.points.map(p => [D(p[0]).getTime(), p[1]]);
  if (pts.length) {
    const d = pts.map((p, i) => (i ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' '), last = pts[pts.length - 1];
    s += `<path class="line" id="sparkLine" d="${d}"/><circle class="halo" cx="${x(last[0])}" cy="${y(last[1])}" r="5"/><circle class="end" cx="${x(last[0])}" cy="${y(last[1])}" r="4.5"/>`;
  }
  svg.innerHTML = s;
  const line = $('sparkLine'), animate = lastSparkTs !== g.ts && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (line && animate && lastSparkTs === null) { const len = line.getTotalLength(); line.style.strokeDasharray = len; line.style.strokeDashoffset = len; line.style.animation = 'draw 1.6s ease-out forwards'; }
  if (lastSparkTs !== g.ts) {
    const el = $('nowVal'), target = g.mg, start = performance.now(), from = lastSparkTs === null ? Math.round(target * 0.6) : +el.textContent || target;
    (function tick(now) { const k = animate ? Math.min(1, (now - start) / 1200) : 1; el.textContent = Math.round(from + (target - from) * k); if (k < 1) requestAnimationFrame(tick); })(start);
  }
  lastSparkTs = g.ts;
  const [rot, word] = TREND[g.trend] || TREND[3];
  $('trendArrow').style.transform = rot;
  $('trendText').textContent = `${word} · read ${g.age_min < 1 ? 'just now' : dur(g.age_min) + ' ago'}`;
}

// ---------- insulin ----------
function renderInsulin(newestId) {
  ['Humalog', 'Tresiba'].forEach(type => {
    const c = INS[type], last = S.last_dose[type], el = $('tile-' + type);
    el.classList.toggle('open', c.open);
    const when = last ? (() => { const d = D(last.at), today = d.toDateString() === NOWD.toDateString(); return `${today ? '' : d.toDateString() === new Date(NOWD - 864e5).toDateString() ? 'yesterday ' : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' '}${fmt(d)} (${ago(d, NOWD)})`; })() : '';
    let h = `<div class="ins-top"><span class="pen" style="--c:${c.color}"></span><div><b>${type}</b><span>${c.kind}</span></div></div>
      <p class="ins-last">${last ? `Last: <b>${last.units} u</b>, ${when}` : 'Nothing logged yet'}</p>`;
    if (c.open) {
      h += `<div class="ins-form">
        <div class="ins-row"><div class="dose inset"><button data-act="ins-minus" data-type="${type}" aria-label="One unit less">−</button><output>${c.units} u</output><button data-act="ins-plus" data-type="${type}" aria-label="One unit more">+</button></div></div>
        <div class="when" role="group" aria-label="When">${[[0, 'Now'], [15, '15 min ago'], [30, '30 min ago'], [60, '1 h ago']].map(([a, l]) => `<button data-act="ins-when" data-type="${type}" data-ago="${a}" aria-pressed="${c.ago === a}">${l}</button>`).join('')}</div>
        <div class="ins-row"><button class="btn primary" data-act="ins-save" data-type="${type}">Log ${c.units} u ${type}</button><button class="btn" data-act="ins-cancel" data-type="${type}">Cancel</button></div></div>`;
    } else h += `<button class="btn" data-act="ins-open" data-type="${type}">Log ${type}</button>`;
    el.innerHTML = h;
  });
  const today = S.doses;
  $('insList').innerHTML = today.map(d => `<li${d.id === newestId ? ' class="new"' : ''}><i style="background:${INS[d.insulin].color}"></i><time>${fmt(D(d.at))}</time><b>${d.units} u</b> ${d.insulin}<span>${esc(d.source || '')}</span></li>`).join('') || '<li>Nothing logged today</li>';
  const sumH = today.filter(d => d.insulin === 'Humalog').reduce((a, d) => a + d.units, 0);
  $('insHead').textContent = `Today's insulin · ${sumH} u Humalog`;
}
async function insulinAct(btn) {
  const type = btn.dataset.type, c = INS[type], act = btn.dataset.act;
  if (act === 'ins-open') { c.open = true; c.ago = 0; const l = S.last_dose[type]; if (l) c.units = l.units; }
  if (act === 'ins-cancel') c.open = false;
  if (act === 'ins-minus') c.units = Math.max(1, c.units - 1);
  if (act === 'ins-plus') c.units = c.units + 1;
  if (act === 'ins-when') c.ago = +btn.dataset.ago;
  if (act === 'ins-save') {
    c.open = false;
    try {
      const r = await api('/api/doses', { json: { insulin: type, units: c.units, ago: c.ago } });
      await refresh(); renderInsulin(r.id);
      toast(`Logged ${c.units} u ${type} at ${fmt(D(r.at))}`, async () => { await api(`/api/doses/${r.id}`, { method: 'DELETE' }); refresh(); });
    } catch (e) { toast(e.message); }
    return;
  }
  renderInsulin();
}

// ---------- coffee and water ----------
const CUP = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M16 11h1.5a2.5 2.5 0 0 1 0 5H16"/><path d="M8 3c0 1.5 1 1.5 1 3M12 3c0 1.5 1 1.5 1 3"/></svg>';
const DROP = cls => `<svg class="${cls}" width="14" height="19" viewBox="0 0 14 19" aria-hidden="true"><path d="M7 1C7 1 1 9 1 12.5a6 6 0 0 0 12 0C13 9 7 1 7 1Z"/></svg>`;
let lastWater = null;
function renderDrinks() {
  const c = S.drinks.filter(d => d.kind === 'coffee'), w = S.drinks.filter(d => d.kind === 'water'), mg = c.reduce((a, d) => a + (d.mg || 0), 0);
  const goal = +S.settings.water_goal, ml = +S.settings.glass_ml, lc = c[c.length - 1], lw = w[w.length - 1];
  $('drink-coffee').innerHTML = `<div class="ins-top"><span class="ico" style="background:#8A5A3C">${CUP}</span><div><b>Coffee and chai</b><span>${c.length} cup${c.length === 1 ? '' : 's'} today, about ${Math.round(mg)} mg caffeine</span></div></div>
    <p class="ins-last">${lc ? `Last: <b>${esc(lc.type)}</b> at ${fmt(D(lc.at))} (${ago(D(lc.at), NOWD)})` : 'None today'}</p>
    <div class="btns"><button class="btn" data-act="drink" data-drink="coffee" data-type="Filter coffee">+ Filter coffee</button><button class="btn" data-act="drink" data-drink="coffee" data-type="Chai">+ Chai</button></div>`;
  const drops = Array.from({ length: Math.max(goal, w.length) }, (_, i) => DROP((i < w.length ? 'on' : '') + (i === w.length - 1 && lastWater !== null && w.length > lastWater ? ' new' : ''))).join('');
  $('drink-water').innerHTML = `<div class="ins-top"><span class="ico" style="background:var(--info)"><svg width="18" height="22" viewBox="0 0 14 19"><path d="M7 1C7 1 1 9 1 12.5a6 6 0 0 0 12 0C13 9 7 1 7 1Z" fill="#fff"/></svg></span><div><b>Water</b><span>${w.length} of ${goal} glasses, ${(w.length * ml / 1000).toFixed(2).replace(/\.?0+$/, '')} L</span></div></div>
    <div class="drops" aria-hidden="true">${drops}</div>
    <div class="btns"><button class="btn" data-act="drink" data-drink="water">+ Glass of water</button><span class="hint" style="align-self:center">${lw ? `Last at ${fmt(D(lw.at))}` : ''}</span></div>`;
  lastWater = w.length;
}
async function addDrink(btn) {
  const kind = btn.dataset.drink, type = btn.dataset.type;
  try {
    const id = await PP.addDrink(kind, type); await refresh();
    toast(kind === 'coffee' ? `Logged a ${type.toLowerCase()}` : 'Logged a glass of water', async () => { await api(`/api/drinks/${id}`, { method: 'DELETE' }); refresh(); });
  } catch (e) { toast(e.message); }
}

// ---------- meal cards ----------
const SLOTS = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
const pending = [];   // photos on their way up
function cardHTML(m) {
  const v = PP.view(m), [pc, pt] = PP.PILL[v.pill];
  const title = m.uploading ? 'New photo' : m.dish ? esc(m.dish) : 'New meal';
  const extra = PP.extraHTML(m, v, false);
  const d = D(m.at), hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  const tools = m.uploading ? '' : `<div class="tools">
      <label>Meal <select data-edit="slot" aria-label="Meal">${SLOTS.map(s => `<option${s === m.slot ? ' selected' : ''}>${s}</option>`).join('')}</select></label>
      <label>Eaten at <input type="time" data-edit="at" value="${hm}" aria-label="Eaten at"></label>
      <button class="del" data-act="delete">Delete</button></div>`;
  return `${PP.plateHTML(m, v)}
    <div class="card-body">
      <div class="card-top"><h3>${title}</h3><span class="pill ${pc}"><i></i>${pt}</span></div>
      <p class="meta">${PP.metaHTML(m, v, false)}</p>
      ${PP.trackHTML(m, v)}
      ${extra ? `<div class="extra">${extra}</div>` : ''}${tools}
    </div>`;
}
const cardCache = {};
function renderMeals() {
  const wrap = $('cards'), meals = [...pending, ...S.meals];
  const keep = new Set();
  meals.forEach(m => {
    const id = 'c-' + m.id; keep.add(id);
    let el = $(id);
    if (!el) { el = document.createElement('article'); el.id = id; el.className = 'card raised'; el.dataset.id = m.id; }
    const html = cardHTML(m);
    const editing = el.contains(document.activeElement) && document.activeElement.matches('input,select');
    if (cardCache[id] !== html && !editing) { el.innerHTML = html; cardCache[id] = html; }
    el.hidden = hideDone && m.status === 'done';
    wrap.appendChild(el);
  });
  [...wrap.children].forEach(el => { if (!keep.has(el.id)) { el.remove(); delete cardCache[el.id]; } });
  if (!meals.length) wrap.innerHTML = `<div class="empty raised"><b>No meals yet today</b>Snap your plate on your iPhone, or drop a photo above.</div>`;
  const n = PP.counts(meals);
  $('counts').textContent = `${n.turn} waiting for you · ${n.watching} watching · ${n.done} done`;
  $('barText').textContent = n.turn ? `${n.turn} meal${n.turn > 1 ? 's need' : ' needs'} you. Pick the dish or log your dose.` : n.watching ? `Nothing needs you. ${n.watching} meal${n.watching === 1 ? ' is' : 's are'} being watched.` : 'Nothing needs you right now.';
  const b = $('barBtn'); b.textContent = n.turn ? `Show me (${n.turn})` : 'All caught up'; b.disabled = !n.turn;
}
function mealById(id) { return [...pending, ...S.meals].find(m => String(m.id) === String(id)); }

async function addPhotos(files) {
  for (const f of files) {
    if (!f.type.startsWith('image/') && !/\.(heic|heif|jpe?g|png)$/i.test(f.name)) continue;
    const tmp = { id: 'up' + Math.random().toString(36).slice(2), uploading: true, at: PP.isoLocal(new Date()), slot: '', status: 'dish', localThumb: URL.createObjectURL(f) };
    pending.unshift(tmp); renderMeals();
    try { await PP.uploadPhoto(f, 'pc'); } catch (e) { toast(e.message); }
    pending.splice(pending.indexOf(tmp), 1); URL.revokeObjectURL(tmp.localThumb);
    await refresh();
  }
}

// ---------- clicks ----------
document.addEventListener('click', async e => {
  const btn = e.target.closest('[data-act]'); if (!btn) return;
  const act = btn.dataset.act;
  if (act.startsWith('ins-')) return insulinAct(btn);
  if (act === 'drink') return addDrink(btn);
  const card = btn.closest('[data-id]'); if (!card) return;
  const m = mealById(card.dataset.id); if (!m || m.uploading) return;
  await PP.mealAct(btn, m, local => refresh(local));
});
document.addEventListener('input', e => {
  if (!e.target.classList.contains('pick-input')) return;
  const m = mealById(e.target.dataset.id); if (!m) return;
  PP.doseDraft(m).q = e.target.value;
  const card = e.target.closest('.card'), box = card.querySelector('.results');
  const tmp = document.createElement('div'); tmp.innerHTML = PP.extraHTML(m, PP.view(m), false);
  box.innerHTML = tmp.querySelector('.results').innerHTML;
});
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.classList.contains('pick-input')) { const first = e.target.closest('.pick').querySelector('.results .chip'); if (first) first.click(); }
});
document.addEventListener('change', async e => {
  const f = e.target.dataset.edit; if (!f) return;
  const m = mealById(e.target.closest('[data-id]').dataset.id); if (!m) return;
  let body;
  if (f === 'slot') body = { slot: e.target.value };
  else { const [h, mi] = e.target.value.split(':').map(Number); const d = D(m.at); d.setHours(h, mi, 0, 0); body = { at: PP.isoLocal(d) }; }
  try { await api(`/api/meals/${m.id}`, { json: body }); e.target.blur(); refresh(); } catch (err) { toast(err.message); }
});
$('barBtn').addEventListener('click', () => {
  const m = S.meals.find(x => PP.view(x).pill === 'turn'); if (!m) return; showPage('log');
  const el = $('c-' + m.id); el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1400);
});
$('clearBtn').addEventListener('click', e => { hideDone = !hideDone; e.target.textContent = hideDone ? 'Show finished' : 'Hide finished'; renderMeals(); });
$('addBtn').addEventListener('click', () => $('fileIn').click());
$('fileIn').addEventListener('change', e => { addPhotos([...e.target.files]); e.target.value = ''; });
$('noPhotoBtn').addEventListener('click', async () => { try { await api('/api/meals', { body: new FormData() }); refresh(); } catch (e) { toast(e.message); } });
const zone = $('zone');
['dragenter', 'dragover'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add('hot'); }));
['dragleave', 'drop'].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.remove('hot'); }));
zone.addEventListener('drop', e => addPhotos([...e.dataTransfer.files]));
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => e.preventDefault());

// ---------- pages ----------
function showPage(p) {
  ['log', 'insights'].forEach(k => { const el = $('page-' + k); el.hidden = k !== p; if (k === p) { el.classList.remove('enter'); void el.offsetWidth; el.classList.add('enter'); } });
  document.querySelectorAll('.pages button').forEach(b => b.setAttribute('aria-current', b.dataset.page === p ? 'page' : 'false'));
  if (p === 'insights') renderInsights(period);
  const f = $('askFab'); f.classList.remove('landed'); void f.offsetWidth; f.classList.add('landed'); setTimeout(() => f.classList.remove('landed'), 900);
}
document.querySelector('.pages').addEventListener('click', e => { const b = e.target.closest('[data-page]'); if (b) showPage(b.dataset.page); });

// ---------- insights ----------
let insAt = 0;
function maybeInsights() { if (Date.now() - insAt > 60e3) renderInsights(period, true); }
function tileHTML([label, val, sub, tone, bar]) {
  if (Array.isArray(tone)) { bar = tone; tone = ''; }
  return `<div class="tile inset"><span>${esc(label)}</span><b>${esc(val)}</b><small class="${tone || ''}">${esc(sub)}</small>${bar ? `<div class="tir" aria-hidden="true"><i style="width:${bar[0]}%;background:var(--high)"></i><i style="width:${bar[1]}%;background:var(--pass)"></i><i style="width:${bar[2]}%;background:var(--yellow)"></i></div>` : ''}</div>`;
}
function barChart(labels, series, opts = {}) {
  const W = opts.w || 640, H = opts.h || 170, pl = 6, pr = 6, pt = 18, pb = 24, n = labels.length, g = series.length;
  if (!n) return `<p class="hint">Nothing logged yet.</p>`;
  const max = Math.max(...series.flatMap(x => x.vals), opts.goal || 0) * 1.15 || 1;
  const cw = (W - pl - pr) / n, bw = Math.min(opts.bw || 30, cw * 0.72 / g), gap = 4, ph = H - pt - pb;
  let s = '';
  if (opts.goal) { const gy = pt + ph * (1 - opts.goal / max); s += `<line class="goal" x1="${pl}" x2="${W - pr}" y1="${gy}" y2="${gy}"/><text class="goal-t" x="${W - pr}" y="${gy - 4}" text-anchor="end">goal ${opts.goal}</text>`; }
  labels.forEach((l, i) => {
    const cx = pl + cw * (i + .5), gw = g * bw + (g - 1) * gap;
    series.forEach((se, j) => { const v = se.vals[i] || 0, h = Math.max(2, ph * v / max), x = cx - gw / 2 + j * (bw + gap), y = H - pb - h;
      s += `<rect class="bar-r" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${se.color}" style="--i:${i}"/><text class="bar-v" x="${(x + bw / 2).toFixed(1)}" y="${(y - 4).toFixed(1)}" text-anchor="middle">${se.fmt ? se.fmt(v) : v}</text>`; });
    s += `<text class="bar-l" x="${cx.toFixed(1)}" y="${H - 6}" text-anchor="middle">${esc(l)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || '')}">${s}</svg>`;
}
function dayTimeline(tl) {
  const W = 640, H = 78, t0 = 6 * 60, t1 = 23 * 60, mins = d => d.getHours() * 60 + d.getMinutes(), x = t => 16 + (Math.min(t1, Math.max(t0, t)) - t0) / (t1 - t0) * (W - 32);
  let s = `<line class="axis" x1="16" x2="${W - 16}" y1="40" y2="40"/>`;
  for (let h = 6; h <= 21; h += 3) { const d = new Date(2000, 0, 1, h); s += `<text class="bar-l" x="${x(h * 60).toFixed(1)}" y="${H - 4}" text-anchor="middle">${fmt(d)}</text>`; }
  s += `<line class="now-l" x1="${x(mins(NOWD))}" x2="${x(mins(NOWD))}" y1="14" y2="62"/>`;
  tl.coffee.forEach((a, i) => s += `<circle class="bar-r" style="--i:${i}" cx="${x(mins(D(a))).toFixed(1)}" cy="26" r="7" fill="#8A5A3C"/>`);
  tl.water.forEach((a, i) => s += `<circle class="bar-r" style="--i:${i}" cx="${x(mins(D(a))).toFixed(1)}" cy="54" r="6" fill="#2563C8"/>`);
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Coffee and water through the day">${s}</svg>`;
}
const riseCls = v => v == null ? '' : v >= 60 ? ' hi' : v < 40 ? ' lo' : '';
async function renderInsights(p, quiet) {
  period = p;
  document.querySelectorAll('#periodSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.period === p));
  let I; try { I = await api('/api/insights?period=' + p); } catch (e) { toast(e.message); return; }
  insAt = Date.now();
  $('periodNote').textContent = I.note;
  const c = I.coach;
  $('coachNext').textContent = c.next;
  $('coachTiles').innerHTML = c.tiles.map(tileHTML).join('');
  $('coachKeep').innerHTML = c.keep.map(x => `<li>${esc(x)}</li>`).join('') || '<li>Nothing yet</li>';
  $('coachTry').innerHTML = c.try.map(x => `<li>${esc(x)}</li>`).join('') || '<li>Nothing stands out yet</li>';
  const doc = $('coachDoc'); doc.hidden = !c.doc; doc.innerHTML = c.doc ? `<b>For your doctor</b><span>${esc(c.doc)}</span>` : '';
  const N = I.nutrition;
  $('nutTiles').innerHTML = N.tiles.map(tileHTML).join('');
  $('nutChart').innerHTML = (N.per_day ? '<p class="hint" style="margin:0 0 4px">Average per day, each week</p>' : '') +
    barChart(N.labels, [{ vals: N.carbs, color: '#FFC700', fmt: v => p === 'day' ? v + ' g' : v }, { vals: N.protein, color: '#3D4B63', fmt: v => p === 'day' ? v + ' g' : v }], { label: 'Carbs and protein' });
  const F = I.foods, cols = ['Breakfast', 'Lunch', 'Dinner', 'Snacks'];
  $('foodNote').textContent = F.note;
  $('foodGrid').innerHTML = cols.map(col => {
    const list = F.cols[col] || [];
    if (F.mode === 'day') return `<div class="food-col inset"><h3>${col}</h3><ul>${list.map(m => `<li><span>${esc(m.dish)}</span><b>${m.carbs ?? '-'} g</b><small>${m.time}${m.rise != null ? ` · <span class="rise${riseCls(m.rise)}">rise +${m.rise}</span>` : m.watching ? ' · watching' : ''}</small></li>`).join('') || '<li><small>Nothing logged</small></li>'}</ul></div>`;
    const max = Math.max(1, ...list.map(x => x.n)), tot = list.reduce((a, x) => a + x.n, 0);
    return `<div class="food-col inset"><h3>${col}<span>${tot} logged</span></h3><ul>${list.map((x, i) => `<li style="animation-delay:${i * 50}ms"><span>${esc(x.dish)}</span><b>×${x.n}</b><span class="fbar"><i style="width:${x.n / max * 100}%"></i></span><small>${x.rise != null ? `<span class="rise${riseCls(x.rise)}">average rise +${x.rise}</span>` : 'no finished reading yet'}</small></li>`).join('') || '<li><small>Nothing logged</small></li>'}</ul></div>`;
  }).join('');
  const R = I.drinks;
  $('drinkTiles').innerHTML = R.tiles.map(tileHTML).join('');
  if (p === 'day') $('drinkChart').innerHTML = dayTimeline(R.timeline);
  else {
    const f = v => (+v).toFixed(R.per_day ? 1 : 0);
    $('drinkChart').innerHTML = `<div class="two-charts"><div><h3>Cups per day${R.per_day ? ', by week' : ''}</h3>${barChart(R.labels, [{ vals: R.cups, color: '#8A5A3C', fmt: f }], { w: 320, h: 150, bw: 22, label: 'Coffee and chai per day' })}</div><div><h3>Glasses of water per day${R.per_day ? ', by week' : ''}</h3>${barChart(R.labels, [{ vals: R.water, color: '#2563C8', fmt: f }], { w: 320, h: 150, bw: 22, goal: R.goal, label: 'Water per day' })}</div></div>`;
  }
}
$('periodSeg').addEventListener('click', e => { const b = e.target.closest('[data-period]'); if (b) renderInsights(b.dataset.period); });

// ---------- Ask ----------
let CHIPS = [];
function askSay(who, html, guard) {
  const el = document.createElement('div'); el.className = 'msg ' + who + (guard ? ' guard' : ''); el.innerHTML = html;
  const log = $('askLog'); log.appendChild(el); log.scrollTop = log.scrollHeight; return el;
}
const chipHTML = list => list.map(c => `<button type="button">${esc(c)}</button>`).join('');
async function askSend(q) {
  q = q.trim(); if (!q) return;
  askSay('me', esc(q)); $('askChips').innerHTML = '';
  const t = askSay('bot', '<div class="typing"><i></i><i></i><i></i></div>'); t.style.padding = '0';
  document.body.classList.add('busy');
  const started = Date.now();
  let a; try { a = await api('/api/ask', { json: { q } }); } catch (e) { a = { html: `<p>${esc(e.message)}</p>`, chips: CHIPS.slice(0, 3) }; }
  setTimeout(() => { t.remove(); document.body.classList.remove('busy'); askSay('bot', a.html, a.guard); $('askChips').innerHTML = chipHTML(a.chips || []); }, Math.max(0, 600 - (Date.now() - started)));
}
function initAsk() {
  const fab = $('askFab'), panel = $('askPanel');
  let pos = { x: innerWidth - 150, y: innerHeight - 170 };
  try { const sv = JSON.parse(localStorage.getItem('ppAskPos')); if (sv && sv.x != null) pos = sv; } catch (e) {}
  const place = (x, y) => { pos.x = Math.min(Math.max(8, x), innerWidth - fab.offsetWidth - 8); pos.y = Math.min(Math.max(8, y), innerHeight - fab.offsetHeight - 8); fab.style.left = pos.x + 'px'; fab.style.top = pos.y + 'px'; };
  const placePanel = () => {
    const w = panel.offsetWidth, h = panel.offsetHeight, right = pos.x > innerWidth / 2, low = pos.y > innerHeight / 2;
    const x = right ? pos.x + fab.offsetWidth - w : pos.x, y = low ? pos.y - h - 12 : pos.y + fab.offsetHeight + 12;
    panel.style.left = Math.min(Math.max(16, x), innerWidth - w - 16) + 'px'; panel.style.top = Math.min(Math.max(16, y), innerHeight - h - 16) + 'px';
  };
  const toggle = open => {
    open = open ?? !panel.classList.contains('open'); panel.classList.toggle('open', open); fab.setAttribute('aria-expanded', open);
    if (!open) { fab.classList.remove('landed'); void fab.offsetWidth; fab.classList.add('landed'); setTimeout(() => fab.classList.remove('landed'), 900); }
    if (open) {
      placePanel();
      if (!$('askLog').children.length) { askSay('bot', '<p>Hi Nikhil. Ask me about any dish, meal or pattern in your log.</p>'); $('askChips').innerHTML = chipHTML(CHIPS); }
      setTimeout(() => $('askInput').focus(), 200);
    }
  };
  place(pos.x, pos.y);
  let start = null, dragged = false;
  fab.addEventListener('pointerdown', e => { start = { px: e.clientX, py: e.clientY, x: pos.x, y: pos.y }; dragged = false; fab.setPointerCapture(e.pointerId); });
  fab.addEventListener('pointermove', e => { if (!start) return; const dx = e.clientX - start.px, dy = e.clientY - start.py;
    if (!dragged && Math.hypot(dx, dy) > 5) { dragged = true; fab.classList.add('dragging'); }
    if (dragged) { place(start.x + dx, start.y + dy); if (panel.classList.contains('open')) placePanel(); } });
  fab.addEventListener('pointerup', () => { start = null; fab.classList.remove('dragging'); if (dragged) { try { localStorage.setItem('ppAskPos', JSON.stringify(pos)); } catch (e) {} } });
  fab.addEventListener('click', e => { if (dragged) { dragged = false; e.preventDefault(); return; } toggle(); });
  $('askClose').addEventListener('click', () => { toggle(false); fab.focus(); });
  addEventListener('keydown', e => { if (e.key === 'Escape' && panel.classList.contains('open')) { toggle(false); fab.focus(); } });
  addEventListener('resize', () => { place(pos.x, pos.y); if (panel.classList.contains('open')) placePanel(); });
  $('askChips').addEventListener('click', e => { const b = e.target.closest('button'); if (b) askSend(b.textContent); });
  $('askForm').addEventListener('submit', e => { e.preventDefault(); const i = $('askInput'); askSend(i.value); i.value = ''; });
}

// ---------- settings and about ----------
async function openSettings() {
  const dlg = $('setDlg');
  $('setWater').value = S.settings.water_goal; $('setGlass').value = S.settings.glass_ml; $('setCoffee').value = S.settings.coffee_mg; $('setChai').value = S.settings.chai_mg;
  dlg.showModal();
  try {
    const c = await api('/api/connect');
    $('qrCode').innerHTML = c.qr; $('qrUrl').textContent = c.url;
    const L = c.libre;
    $('libreDetail').textContent = L.status === 'ok' ? 'Connected to LibreLinkUp. Readings come in every 5 minutes.'
      : L.status === 'off' ? `Not set up. Put your LibreLinkUp email, password and region in the .env file${c.env ? ' at ' + c.env : ''}, then restart Plate & Pulse.`
      : `${L.detail}`;
  } catch (e) { $('qrUrl').textContent = e.message; }
}
$('setBtn').addEventListener('click', openSettings);
$('libreHelp').addEventListener('click', openSettings);
$('aboutBtn').addEventListener('click', () => $('aboutDlg').showModal());
document.querySelectorAll('dialog [data-close]').forEach(b => b.addEventListener('click', () => b.closest('dialog').close()));
document.querySelectorAll('dialog').forEach(d => d.addEventListener('click', e => { if (e.target === d) d.close(); }));
$('saveSet').addEventListener('click', async () => {
  try {
    await api('/api/settings', { json: { water_goal: $('setWater').value, glass_ml: $('setGlass').value, coffee_mg: $('setCoffee').value, chai_mg: $('setChai').value } });
    $('setDlg').close(); toast('Settings saved'); refresh();
  } catch (e) { toast(e.message); }
});

// ---------- start ----------
(async () => {
  initAsk();
  PP.loadDishes();
  try { CHIPS = await api('/api/ask/chips'); } catch (e) {}
  await refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
