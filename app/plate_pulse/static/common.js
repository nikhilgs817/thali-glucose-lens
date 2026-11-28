// Shared by the desktop window and the iPhone page: talking to the server, times,
// the five-step meal track, the dish picker and the dose controls.
'use strict';
const PP = (() => {
  const qs = new URLSearchParams(location.search);
  let key = qs.get('k');
  try { if (key) localStorage.setItem('ppKey', key); else key = localStorage.getItem('ppKey'); } catch (e) {}

  async function api(path, opts = {}) {
    const headers = {};
    if (key) headers['X-PP-Key'] = key;
    let body = opts.body;
    if (opts.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.json); }
    const r = await fetch(path, { method: opts.method || (body ? 'POST' : 'GET'), headers, body });
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      const err = new Error(j.detail || j.error || 'Something went wrong. Try again.');
      err.status = r.status; throw err;
    }
    return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
  }
  const withKey = u => u && key ? u + (u.includes('?') ? '&' : '?') + 'k=' + encodeURIComponent(key) : u;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const D = iso => new Date(iso);   // server times are local wall-clock, which the browser reads as local
  function fmt(d) { let h = d.getHours(), m = d.getMinutes(); const ap = h >= 12 ? 'PM' : 'AM'; h = h % 12 || 12; return h + (m ? ':' + String(m).padStart(2, '0') : '') + ' ' + ap; }
  function dur(min) { min = Math.round(min); const h = Math.floor(min / 60), m = min % 60; return h && m ? `${h} h ${m} min` : h ? `${h} h` : `${m} min`; }
  function ago(d, now) { const m = Math.round((now - d) / 60000); if (m < 1) return 'just now'; return dur(m) + ' ago'; }
  function isoLocal(d) { const p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`; }
  const TREND = { 1: ['rotate(90deg)', 'falling fast'], 2: ['rotate(45deg)', 'falling'], 3: ['none', 'steady'], 4: ['rotate(-45deg)', 'rising'], 5: ['rotate(-90deg)', 'rising fast'] };

  // ---------- toast with undo ----------
  let toastTimer, undoFn = null;
  function toast(text, undo) {
    const el = document.getElementById('toast'); if (!el) return;
    document.getElementById('toastText').textContent = text; undoFn = undo || null;
    document.getElementById('toastUndo').hidden = !undo;
    el.classList.add('show'); clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), 6000);
  }
  document.addEventListener('click', e => {
    if (e.target.id === 'toastUndo') { if (undoFn) undoFn(); undoFn = null; document.getElementById('toast').classList.remove('show'); }
  });

  // ---------- dishes ----------
  let DISHES = [];
  async function loadDishes() { try { DISHES = await api('/api/dishes'); } catch (e) {} return DISHES; }
  function matchDishes(q, limit = 6) {
    q = q.trim().toLowerCase(); if (!q) return [];
    const starts = [], has = [];
    DISHES.forEach(d => { const n = d.name.toLowerCase(); if (n.startsWith(q) || n.split(' ').some(w => w.startsWith(q))) starts.push(d); else if (n.includes(q)) has.push(d); });
    return [...starts, ...has].slice(0, limit);
  }

  // ---------- meal steps ----------
  const STEPS = ['Photo', 'Dish', 'Nutrition', 'Your turn', 'Glucose'];
  const PILL = { working: ['working', 'Sending'], turn: ['turn', 'Your turn'], watching: ['watching', 'Watching'], done: ['done', 'Done'] };
  function view(m) {   // where a meal sits on the five-step track
    if (m.uploading) return { step: 0, mode: 'run', pill: 'working', detail: 'Sending to your PC…' };
    if (m.status === 'dish') return { step: 1, mode: 'ask', pill: 'turn', detail: 'Which dish is this?' };
    if (m.status === 'dose') return { step: 3, mode: 'ask', pill: 'turn', detail: '' };
    if (m.status === 'watch') return { step: 4, mode: 'watch', pill: 'watching', detail: '' };
    return { step: 5, mode: 'done', pill: 'done', detail: '' };
  }
  function trackHTML(m, v) {
    let top = '', labels = '';
    STEPS.forEach((name, i) => {
      if (i > 0) { let g = 'groove'; if (i < v.step) g += ' done'; else if (i === v.step) g += v.mode === 'run' ? ' flow' : ' wait'; top += `<div class="${g}" style="grid-column:${i * 2}"></div>`; }
      let cls = 'node', inner = '';
      if (i < v.step) { cls += ' done'; inner = '✓'; }
      else if (i === v.step) {
        if (v.mode === 'run') cls += ' run';
        else if (v.mode === 'ask') { cls += ' ask'; inner = '?'; }
        else if (v.mode === 'watch') {
          cls += ' watch'; const p = Math.min(1, 1 - (m.watch_left ?? 180) / 180), c = 2 * Math.PI * 15;
          inner = `<svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15" fill="none" stroke="#D0D7E2" stroke-width="3"/><circle cx="18" cy="18" r="15" fill="none" stroke="#FFC700" stroke-width="3" stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - p)}"/></svg><span class="dot"></span>`;
        }
      }
      top += `<div class="${cls}" style="grid-column:${i * 2 + 1}">${inner}</div>`;
      labels += `<div class="step-label${i === v.step && v.step < 5 ? ' current' : ''}" style="grid-column:${i * 2 + 1}">${name}</div>`;
    });
    return `<div class="track" aria-label="Steps">${top}${labels}</div>`;
  }
  function plateHTML(m, v) {
    const img = m.localThumb || withKey(m.thumb_url);
    return `<div class="plate${img ? ' photo' : ' empty'}${v.mode === 'run' ? ' spin' : ''}" ${img ? `style="--img:url('${img}')"` : ''} aria-hidden="true"><div class="food"></div></div>`;
  }
  function miniCurve(r) {
    const W = 180, H = 40, dur = 180, lo = 70, hi = 220;
    const x = k => 2 + Math.max(0, k) / dur * (W - 4), y = v => 2 + (hi - Math.min(hi, Math.max(lo, v))) / (hi - lo) * (H - 4);
    const pts = (r && r.curve || []).filter(p => p[0] >= 0);
    const d = pts.map((p, i) => (i ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' ');
    const last = pts[pts.length - 1];
    return `<svg class="mini" viewBox="0 0 ${W} ${H}" aria-hidden="true"><rect class="band" x="2" y="${y(180)}" width="${W - 4}" height="${y(70) - y(180)}" rx="3"/>${d ? `<path class="line" d="${d}"/>` : ''}${last ? `<path class="rest" d="M${x(last[0])} ${y(last[1])} L${x(dur)} ${y(last[1])}"/>` : ''}</svg>`;
  }

  // per-meal drafts kept in the browser while you decide
  const draft = {};
  function doseDraft(m) { if (!(m.id in draft)) draft[m.id] = { units: m.last_dose ?? 0, q: '', adding: null }; return draft[m.id]; }

  function extraHTML(m, v, compact) {
    if (m.status === 'dish' && !m.uploading) {
      const dr = doseDraft(m);
      const sug = (m.suggestions || []).map(s => `<button class="chip" data-act="pick" data-val="${esc(s)}">${esc(s)}</button>`).join('');
      let res = '';
      if (dr.q) {
        const hits = matchDishes(dr.q);
        res = hits.map(d => `<button class="chip" data-act="pick" data-val="${esc(d.name)}">${esc(d.name)}<small>${Math.round(d.carbs)} g</small></button>`).join('');
        if (!hits.some(d => d.name.toLowerCase() === dr.q.trim().toLowerCase()) && dr.q.trim().length >= 2)
          res += `<button class="chip" data-act="newdish">Add “${esc(dr.q.trim())}”</button>`;
      }
      let add = '';
      if (dr.adding) add = `<div class="newdish"><b>${esc(dr.adding)}</b>
        <label>Carbs <input class="field" type="number" inputmode="numeric" min="0" max="400" data-f="carbs" value=""> g</label>
        <label>Protein <input class="field" type="number" inputmode="numeric" min="0" max="200" data-f="protein" value=""> g</label>
        <button class="btn primary" data-act="savenew">Save dish</button><button class="linkbtn" data-act="canceladd">Cancel</button></div>`;
      return `<div class="pick"><span class="hint">Which dish is this? Tap one, or type to search.</span>
        <div class="pick-row">${sug}</div>
        <input class="field pick-input" data-id="${m.id}" placeholder="Search dishes, like poha or dal rice" value="${esc(dr.q)}" autocomplete="off" aria-label="Search dishes">
        <div class="results">${res}</div>${add}</div>`;
    }
    if (m.status === 'dose') {
      const dr = doseDraft(m), u = dr.units;
      const portions = [[0.5, '½'], [1, '1'], [1.5, '1½'], [2, '2']];
      const nut = `<div class="nut"><span class="hint">${m.serving ? esc(m.serving) + ' · ' : ''}portion</span>
        <div class="seg inset" role="group" aria-label="Portion">${portions.map(([k, l]) => `<button data-act="portion" data-val="${k}" aria-pressed="${Math.abs((m.portion || 1) - k) < 0.01}">${l}</button>`).join('')}</div>
        <div class="nudge"><button data-act="carbs" data-val="-5" aria-label="5 g fewer carbs">−5</button><button data-act="carbs" data-val="5" aria-label="5 g more carbs">+5</button></div>
        <button class="linkbtn" data-act="redo">Change dish</button></div>`;
      if (compact) return nut + `<div class="nut"><div class="dose inset"><button data-act="minus" aria-label="One unit less">−</button><output>${u} u</output><button data-act="plus" aria-label="One unit more">+</button></div>
        <button class="btn primary" data-act="confirm" ${u > 0 ? '' : 'disabled'}>Log ${u} u</button><button class="linkbtn" data-act="nodose">No insulin</button></div>`;
      return nut + `<span class="hint">${m.last_dose != null ? `Last time with this dish you logged ${m.last_dose} u.` : 'Log the Humalog you took for this meal.'}</span>
        <div class="dose inset"><button data-act="minus" aria-label="One unit less">−</button><output>${u} u</output><button data-act="plus" aria-label="One unit more">+</button></div>
        <button class="btn primary" data-act="confirm" ${u > 0 ? '' : 'disabled'}>Log ${u} u Humalog</button>
        <button class="btn" data-act="nodose">No insulin for this</button>`;
    }
    if (m.status === 'watch') {
      const r = m.response, left = m.watch_left ?? 0, lt = left ? dur(left) : 'a moment';
      if (compact) return `<span class="hint">${r ? `Peak so far <b>${r.peak}</b> · ` : ''}${lt} left</span>`;
      return miniCurve(r) + `<span class="hint">${r ? `Peak so far <b>${r.peak} mg/dL</b> · ` : 'Waiting for Libre readings · '}${lt} left to watch</span>`;
    }
    if (m.status === 'done') {
      const r = m.response;
      if (!r) return `<span class="hint">No Libre readings around this meal.</span>`;
      const stats = [`Rise <b>${r.rise >= 0 ? '+' : ''}${r.rise}</b> mg/dL`, `Peak <b>${dur(r.peak_min)}</b> after`];
      if (r.back_min != null) stats.push(`Back under 140 in <b>${dur(r.back_min)}</b>`);
      return compact ? `<span class="hint">${stats[0]}</span>` : stats.map(s => `<span class="stat inset">${s}</span>`).join('');
    }
    return '';
  }
  function metaHTML(m, v, compact) {
    let meta = `${esc(m.slot)} · ${fmt(D(m.at))}`;
    if (m.carbs != null) meta += ` · <b>${Math.round(m.carbs)} g</b> carbs` + (compact ? '' : ` · ${Math.round(m.protein || 0)} g protein`);
    if (m.dose_units != null && !compact) meta += ` · ${m.dose_units} u Humalog`;
    if (v.detail && compact) meta += ` · ${v.detail}`;
    return meta;
  }
  function counts(meals) {
    const n = p => meals.filter(m => view(m).pill === p).length;
    return { turn: n('turn'), watching: n('watching'), done: n('done'), working: n('working') };
  }

  // ---------- actions on a meal ----------
  async function mealAct(btn, meal, refresh) {
    const act = btn.dataset.act, dr = doseDraft(meal);
    try {
      if (act === 'pick') { delete draft[meal.id]; await api(`/api/meals/${meal.id}`, { json: { dish: btn.dataset.val } }); }
      else if (act === 'newdish') { dr.adding = dr.q.trim(); refresh(true); setTimeout(() => { const f = document.querySelector(`[data-id="${meal.id}"] [data-f="carbs"]`); if (f) f.focus(); }, 30); return; }
      else if (act === 'canceladd') { dr.adding = null; refresh(true); return; }
      else if (act === 'savenew') {
        const box = btn.closest('.newdish'), c = box.querySelector('[data-f="carbs"]').value, p = box.querySelector('[data-f="protein"]').value;
        if (c === '') { toast('Add the carbs for this dish first'); return; }
        await api(`/api/meals/${meal.id}`, { json: { dish: dr.adding, carbs: +c, protein: +(p || 0) } });
        delete draft[meal.id]; await loadDishes();
      }
      else if (act === 'portion') await api(`/api/meals/${meal.id}`, { json: { portion: +btn.dataset.val } });
      else if (act === 'carbs') await api(`/api/meals/${meal.id}`, { json: { carbs: Math.max(0, (meal.carbs || 0) + +btn.dataset.val) } });
      else if (act === 'redo') { delete draft[meal.id]; await api(`/api/meals/${meal.id}`, { json: { redo: true } }); }
      else if (act === 'minus') { dr.units = Math.max(0, dr.units - 1); refresh(true); return; }
      else if (act === 'plus') { dr.units = Math.min(60, dr.units + 1); refresh(true); return; }
      else if (act === 'confirm') { await api(`/api/meals/${meal.id}`, { json: { dose: dr.units } }); toast(`Logged ${dr.units} u Humalog with ${meal.dish}`); delete draft[meal.id]; }
      else if (act === 'nodose') { await api(`/api/meals/${meal.id}`, { json: { no_dose: true } }); delete draft[meal.id]; }
      else if (act === 'delete') {
        await api(`/api/meals/${meal.id}`, { method: 'DELETE' });
        toast(`Deleted ${meal.dish || 'the meal'}`, async () => { await api(`/api/meals/${meal.id}/restore`, { method: 'POST' }); refresh(); });
      }
      else return false;
      await refresh();
    } catch (e) { toast(e.message); }
    return true;
  }

  async function uploadPhoto(file, source, onLocal) {
    const fd = new FormData(); fd.append('photo', file, file.name || 'meal.jpg'); fd.append('source', source);
    return api('/api/meals', { body: fd });
  }

  async function addDrink(kind, type) {
    const r = await api('/api/drinks', { json: { kind, type } });
    return r.id;
  }

  return { api, withKey, esc, D, fmt, dur, ago, isoLocal, TREND, toast, loadDishes, matchDishes, view, trackHTML, plateHTML, miniCurve, extraHTML, metaHTML, counts, PILL, mealAct, uploadPhoto, addDrink, draft, doseDraft, get key() { return key; } };
})();
