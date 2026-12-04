// iPhone page: snap a meal, one-tap drinks, and finish the dish and dose steps.
'use strict';
const { api, esc, D, fmt, dur, TREND, toast } = PP;
const $ = id => document.getElementById(id);
let S = null, NOWD = new Date();
const pending = [];
const rowCache = {};

if (PP.key) $('manifest').href = '/manifest.webmanifest?k=' + encodeURIComponent(PP.key);

async function refresh(localOnly) {
  if (!localOnly) {
    try { S = await api('/api/state'); $('unpaired').hidden = true; setPill('ok', 'PC connected'); }
    catch (e) {
      if (e.status === 401) { $('unpaired').hidden = false; setPill('off', 'Not paired'); }
      else setPill('warn', 'PC not reachable');
      return;
    }
  }
  if (!S) return;
  NOWD = D(S.now);
  renderGlucose(); renderDrinks(); renderRows();
}
function setPill(cls, txt) { const p = $('pcPill'); p.className = 'pill ' + cls; p.innerHTML = `<i></i>${txt}`; }

function renderGlucose() {
  const g = S.glucose, svg = $('pSpark');
  if (!g) { $('pNow').textContent = '--'; $('pTrend').textContent = 'Libre not connected yet'; svg.innerHTML = ''; return; }
  $('pNow').textContent = g.mg;
  $('pTrend').textContent = `${(TREND[g.trend] || TREND[3])[1]} · ${g.age_min < 1 ? 'just now' : dur(g.age_min) + ' ago'}`;
  const t1 = NOWD.getTime(), t0 = t1 - 3 * 3600e3, lo = 50, hi = 250;
  const x = t => (t - t0) / (t1 - t0) * 200, y = v => (hi - Math.min(hi, Math.max(lo, v))) / (hi - lo) * 48;
  const pts = g.points.map(p => [D(p[0]).getTime(), p[1]]).filter(p => p[0] >= t0);
  const d = pts.map((p, i) => (i ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' ');
  svg.innerHTML = `<rect x="0" y="${y(180)}" width="200" height="${y(70) - y(180)}" fill="#D9EFE3"/>${d ? `<path d="${d}" fill="none" stroke="#3D4B63" stroke-width="2" vector-effect="non-scaling-stroke"/>` : ''}`;
}

function renderDrinks() {
  const c = S.drinks.filter(d => d.kind === 'coffee').length, w = S.drinks.filter(d => d.kind === 'water').length;
  $('pDrinks').textContent = `Today: ${c} coffee or chai · ${w} of ${S.settings.water_goal} water`;
  const t = S.last_dose.Tresiba, chip = $('tresChip');
  const takenToday = t && D(t.at).toDateString() === NOWD.toDateString();
  chip.hidden = !t || takenToday;
  if (t) chip.textContent = `+ Tresiba ${t.units} u`;
}

function rowHTML(m) {
  const v = PP.view(m), [pc, pt] = PP.PILL[v.pill];
  let dots = '';
  for (let i = 0; i < 5; i++) {
    let c = ''; if (i < v.step) c = 'done'; else if (i === v.step) c = v.mode;
    const p = v.mode === 'watch' && i === v.step ? ` style="--p:${Math.round(Math.min(1, 1 - (m.watch_left ?? 180) / 180) * 100)}%"` : '';
    dots += `<i class="${c}"${p}></i>`;
  }
  if (v.step < 5) dots += `<span>${['Photo', 'Dish', 'Nutrition', 'Your turn', 'Glucose'][v.step]}</span>`;
  const extra = PP.extraHTML(m, v, true);
  return `<div class="row raised${m.fresh ? ' new' : ''}" data-id="${m.id}">${PP.plateHTML(m, v)}
    <div style="min-width:0"><div class="row-top"><b>${m.uploading ? 'New photo' : m.dish ? esc(m.dish) : 'New meal'}</b><span class="pill ${pc}"><i></i>${pt}</span></div>
      <p class="meta">${PP.metaHTML(m, v, true)}</p><div class="dots">${dots}</div>${extra ? `<div class="extra">${extra}</div>` : ''}</div></div>`;
}
function renderRows() {
  const wrap = $('pRows'), meals = [...pending, ...S.meals];
  if (!meals.length) { wrap.innerHTML = '<p class="hint" style="text-align:center">Nothing yet today. Tap the yellow button when you eat.</p>'; return; }
  if (wrap.querySelector('.hint')) wrap.innerHTML = '';
  const keep = new Set();
  meals.forEach(m => {
    const id = 'r-' + m.id; keep.add(id);
    let el = $(id);
    const html = rowHTML(m);
    if (!el) { el = document.createElement('div'); el.id = id; }
    const editing = el.contains(document.activeElement) && document.activeElement.matches('input');
    if (rowCache[id] !== html && !editing) { el.innerHTML = html; rowCache[id] = html; }
    wrap.appendChild(el);
  });
  [...wrap.children].forEach(el => { if (!keep.has(el.id)) { el.remove(); delete rowCache[el.id]; } });
}
const mealById = id => [...pending, ...(S ? S.meals : [])].find(m => String(m.id) === String(id));

async function send(files) {
  for (const f of files) {
    const tmp = { id: 'up' + Math.random().toString(36).slice(2), uploading: true, fresh: true, at: PP.isoLocal(new Date()), slot: '', status: 'dish', localThumb: URL.createObjectURL(f) };
    pending.unshift(tmp); renderRows();
    $('pScroll').querySelector('.p-list').scrollIntoView({ behavior: 'smooth', block: 'start' });
    try { await PP.uploadPhoto(f, 'phone'); }
    catch (e) { toast(e.status === 401 ? 'This iPhone isn’t paired. Scan the code on your PC.' : 'Couldn’t reach your PC. Are you on the same Wi-Fi?'); }
    pending.splice(pending.indexOf(tmp), 1); URL.revokeObjectURL(tmp.localThumb);
    await refresh();
  }
}
$('cam').addEventListener('change', e => {
  const f = $('flashCover'); f.classList.remove('go'); void f.offsetWidth; f.classList.add('go');
  send([...e.target.files]); e.target.value = '';
});
$('lib').addEventListener('change', e => { send([...e.target.files]); e.target.value = ''; });
document.querySelector('.shutter').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('cam').click(); } });

document.addEventListener('click', async e => {
  const btn = e.target.closest('[data-act]'); if (!btn) return;
  const act = btn.dataset.act;
  if (act === 'drink') {
    try { const id = await PP.addDrink(btn.dataset.drink, btn.dataset.type); await refresh();
      toast(btn.dataset.drink === 'coffee' ? `Logged a ${btn.dataset.type.toLowerCase()}` : 'Logged a glass of water', async () => { await api(`/api/drinks/${id}`, { method: 'DELETE' }); refresh(); });
    } catch (err) { toast(err.message); }
    return;
  }
  if (act === 'tresiba') {
    const u = S.last_dose.Tresiba.units;
    try { const r = await api('/api/doses', { json: { insulin: 'Tresiba', units: u, ago: 0 } }); await refresh();
      toast(`Logged ${u} u Tresiba`, async () => { await api(`/api/doses/${r.id}`, { method: 'DELETE' }); refresh(); });
    } catch (err) { toast(err.message); }
    return;
  }
  const row = btn.closest('[data-id]'); if (!row) return;
  const m = mealById(row.dataset.id); if (!m || m.uploading) return;
  await PP.mealAct(btn, m, local => refresh(local));
});
document.addEventListener('input', e => {
  if (!e.target.classList.contains('pick-input')) return;
  const m = mealById(e.target.dataset.id); if (!m) return;
  PP.doseDraft(m).q = e.target.value;
  const tmp = document.createElement('div'); tmp.innerHTML = PP.extraHTML(m, PP.view(m), true);
  e.target.closest('.pick').querySelector('.results').innerHTML = tmp.querySelector('.results').innerHTML;
});

(async () => {
  PP.loadDishes();
  await refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 6000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
