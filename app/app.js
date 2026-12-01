/* Org Chart Inference viewer. Reads precomputed files from ./data (no server code, no secrets). */
(function () {
  'use strict';
  const L = window.OrgLogic;
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const state = {
    index: [], metrics: null, company: null, graph: null, cache: new Map(),
    threshold: 0.97, truth: false, collapsed: new Set(), highlight: null, tab: 'chart',
  };
  const $ = (id) => document.getElementById(id);

  // ---------- small DOM helpers ----------
  function h(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function svg(tag, attrs, text) {
    const e = document.createElementNS(SVG_NS, tag);
    for (const k of Object.keys(attrs || {})) e.setAttribute(k, String(attrs[k]));
    if (text !== undefined) e.textContent = text;
    return e;
  }
  const pct = (x, d = 1) => (x === null || x === undefined ? 'n/a' : (100 * x).toFixed(d) + '%');
  async function getJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error('Could not load ' + url + ' (' + r.status + ')');
    return r.json();
  }

  // ---------- loading ----------
  async function init() {
    try {
      const [index, metrics] = await Promise.all([getJSON('data/index.json'), getJSON('data/metrics.json')]);
      state.index = index;
      state.metrics = metrics;
      state.threshold = metrics.default_tau;
    } catch (err) {
      $('tree').replaceChildren(h('p', 'note', 'No data found. Run scripts/export_app_data.py first. (' + err.message + ')'));
      return;
    }
    const slider = $('threshold');
    slider.value = String(state.threshold);
    slider.addEventListener('input', () => { state.threshold = parseFloat(slider.value); refresh(); });
    $('truth').addEventListener('change', (e) => { state.truth = e.target.checked; refresh(); });
    $('company-search').addEventListener('input', fillCompanies);
    $('company-select').addEventListener('change', (e) => loadCompany(e.target.value));
    $('find').addEventListener('input', renderFind);
    $('unplaced-filter').addEventListener('input', renderUnplaced);
    $('expand-all').addEventListener('click', () => { state.collapsed.clear(); renderChart(); });
    $('collapse-all').addEventListener('click', () => {
      state.collapsed = new Set(state.graph ? state.graph.roots : []);
      for (const [id, kids] of state.graph ? state.graph.children : []) if (kids.length) state.collapsed.add(id);
      renderChart();
    });
    for (const t of ['chart', 'unplaced', 'accuracy']) $('tab-btn-' + t).addEventListener('click', () => setTab(t));
    fillCompanies();
    renderAccuracy();
    const first = state.index.find((c) => c.edges >= 8) || state.index[0];
    if (first) { $('company-select').value = first.id; loadCompany(first.id); }
  }

  function fillCompanies() {
    const q = $('company-search').value.trim().toLowerCase();
    const sel = $('company-select');
    sel.replaceChildren();
    const list = state.index.filter((c) => !q || (c.name + ' ' + c.industry).toLowerCase().includes(q)).slice(0, 300);
    for (const c of list) {
      const o = h('option', '', c.name + ' (' + c.people + ' people)');
      o.value = c.id;
      sel.appendChild(o);
    }
    if (state.company) sel.value = state.company.id;
  }

  async function loadCompany(id) {
    if (!state.cache.has(id)) {
      try { state.cache.set(id, await getJSON('data/companies/' + id + '.json')); }
      catch (err) { $('tree').replaceChildren(h('p', 'note', err.message)); return; }
    }
    state.company = state.cache.get(id);
    state.highlight = null;
    state.collapsed.clear();
    $('find').value = '';
    const meta = state.index.find((c) => c.id === id);
    $('company-meta').textContent = state.company.industry + ' | ' + state.company.people.length + ' people' +
      (meta && meta.heldout ? ' | held-out company (weights were not fitted on it)' : '');
    refresh(true);
  }

  // ---------- refresh everything that depends on the company / threshold / overlay ----------
  function refresh(newCompany) {
    $('threshold-label').textContent = (100 * state.threshold).toFixed(1) + '%';
    if (!state.company) return;
    state.graph = L.buildGraph(state.company.people, state.threshold);
    if (newCompany && state.graph.placed.size > 400) {              // keep big charts readable
      for (const [id, kids] of state.graph.children) if (kids.length && state.graph.parent.has(id)) state.collapsed.add(id);
    }
    renderChart();
    renderFind();
    renderUnplaced();
    renderAccuracy();
  }

  function setTab(t) {
    state.tab = t;
    for (const name of ['chart', 'unplaced', 'accuracy']) {
      $('tab-' + name).hidden = name !== t;
      const b = $('tab-btn-' + name);
      if (name === t) b.classList.add('active'); else b.classList.remove('active');
    }
  }

  // ---------- org chart ----------
  function personLabel(p) { return p ? p.n + ' (' + (p.t || 'no title') + ')' : 'nobody in the data'; }

  function renderChart() {
    const g = state.graph;
    const people = state.company.people;
    const tree = $('tree');
    tree.replaceChildren();

    const shown = people.filter((p) => L.isShown(p, state.threshold)).length;
    let text = shown + ' links shown among ' + people.length + ' people; ' + g.placed.size + ' people appear in the chart.';
    if (state.truth) {
      const e = L.evaluate(people, state.threshold);
      text += ' Graded against the truth: ' + e.correct + ' correct, ' + e.wrong + ' wrong' +
        (e.precision === null ? '' : ' (' + pct(e.precision) + ' right)') + '; ' + pct(e.coverage) + ' of the real links found.';
    }
    $('summary').textContent = text;

    for (const rootId of g.roots) tree.appendChild(renderNode(rootId, g));
    if (!g.roots.length) tree.appendChild(h('p', 'note', 'No links are confident enough at this level. Lower the confidence slider.'));
  }

  function renderNode(id, g) {
    const p = g.byId.get(id);
    const kids = g.children.get(id) || [];
    const wrap = h('div', 'node');
    wrap.id = 'n-' + id;

    const hasParent = g.parent.has(id);
    const card = h('div', 'card ' + (hasParent ? L.confidenceClass(p.bp) : 'root-card'));
    if (state.highlight === id) card.classList.add('highlight');

    if (kids.length) {
      const collapsed = state.collapsed.has(id);
      const btn = h('button', 'toggle', (collapsed ? '+ ' : '- ') + kids.length);
      btn.addEventListener('click', () => {
        if (state.collapsed.has(id)) state.collapsed.delete(id); else state.collapsed.add(id);
        renderChart();
      });
      card.appendChild(btn);
    }
    card.appendChild(h('div', 'name', p.n));
    card.appendChild(h('div', 'title', p.t || 'no title'));
    const chips = h('div', 'chips');
    if (p.f) chips.appendChild(h('span', 'chip', p.f));
    if (p.r !== null && p.r !== undefined) chips.appendChild(h('span', 'chip', L.RANK_NAMES[p.r] || ''));
    if (hasParent) {
      chips.appendChild(h('span', 'chip ' + L.confidenceClass(p.bp), Math.round(p.bp * 100) + '% sure'));
      if (state.truth) {
        if (p.bc === p.tm) {
          card.classList.add('truth-ok');
          chips.appendChild(h('span', 'badge-ok', 'correct'));
        } else {
          card.classList.add('truth-bad');
          chips.appendChild(h('span', 'badge-bad', 'wrong: really reports to ' + personLabel(g.byId.get(p.tm))));
        }
      }
    } else if (p.r !== 0) {
      chips.appendChild(h('span', 'chip', 'manager not shown'));
    }
    card.appendChild(chips);
    wrap.appendChild(card);

    if (kids.length && !state.collapsed.has(id)) {
      const box = h('div', 'children');
      for (const k of kids) box.appendChild(renderNode(k, g));
      wrap.appendChild(box);
    }
    return wrap;
  }

  // ---------- "who is the ...?" ----------
  function renderFind() {
    const box = $('find-results');
    box.replaceChildren();
    if (!state.company) return;
    const q = $('find').value;
    const found = L.findPeople(state.company.people, q);
    if (q.trim() && !found.length) box.appendChild(h('p', 'note', 'Nobody in this company matches that.'));
    for (const p of found.slice(0, 6)) {
      const shown = L.isShown(p, state.threshold);
      const a = h('div', 'answer' + (shown || p.d === 'top' ? '' : ' none'));
      a.appendChild(h('div', 'who', p.n + ', ' + (p.t || 'no title')));
      let line;
      if (p.d === 'top') line = 'Top of the company.';
      else if (shown) {
        const m = state.graph.byId.get(p.bc);
        line = 'Reports to ' + personLabel(m) + ', ' + Math.round(p.bp * 100) + '% sure.';
        if (state.truth) line += p.bc === p.tm ? ' (Correct.)' : ' (Wrong: really ' + personLabel(state.graph.byId.get(p.tm)) + '.)';
      } else line = 'No confident answer. ' + L.reasonFor(p, state.threshold) + '.';
      a.appendChild(h('div', 'why', line));
      a.addEventListener('click', () => focusPerson(p.id));
      box.appendChild(a);
    }
    if (found.length > 6) box.appendChild(h('p', 'note', found.length + ' matches; showing the most senior 6.'));
  }

  function focusPerson(id) {
    if (!state.graph.placed.has(id)) { setTab('unplaced'); $('unplaced-filter').value = state.graph.byId.get(id).n; renderUnplaced(); return; }
    for (const anc of L.pathToTop(id, state.graph)) state.collapsed.delete(anc);
    state.highlight = id;
    renderChart();
    const node = $('n-' + id);
    if (node && node.scrollIntoView) node.scrollIntoView({ block: 'center' });
  }

  // ---------- people without a shown manager ----------
  function renderUnplaced() {
    const box = $('unplaced-list');
    box.replaceChildren();
    if (!state.graph) return;
    const q = $('unplaced-filter').value.trim().toLowerCase();
    const groups = new Map();
    for (const p of state.graph.unplaced) {
      const reason = L.reasonFor(p, state.threshold);
      const key = reason.startsWith('Not confident') ? 'Not confident enough' : reason;
      if (q && !(p.n + ' ' + (p.t || '') + ' ' + key).toLowerCase().includes(q)) continue;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(p);
    }
    if (!groups.size) box.appendChild(h('p', 'note', 'Nobody to show.'));
    for (const [key, list] of [...groups].sort((a, b) => b[1].length - a[1].length)) {
      box.appendChild(h('div', 'group-h', key + ': ' + list.length));
      for (const p of list.slice(0, 150)) {
        const row = h('div', 'row');
        row.appendChild(h('div', '', p.n + ', ' + (p.t || 'no title')));
        let why = '';
        if (p.bc && p.bp !== null) why = 'Closest guess: ' + personLabel(state.graph.byId.get(p.bc)) + ', ' + Math.round(p.bp * 100) + '% sure.';
        if (state.truth && p.ts === 'resolved') why += ' Really reports to ' + personLabel(state.graph.byId.get(p.tm)) + '.';
        if (state.truth && p.ts === 'manager_not_in_data') why += ' Their real manager is not in the data.';
        if (why) row.appendChild(h('div', 'why', why));
        box.appendChild(row);
      }
      if (list.length > 150) box.appendChild(h('p', 'note', 'Showing the first 150 of ' + list.length + '.'));
    }
  }

  // ---------- accuracy tab ----------
  function lineChart(rows, markerX) {
    const W = 720, H = 300, m = { l: 44, r: 16, t: 14, b: 38 };
    const s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', role: 'img' });
    const xs = rows.map((r) => r.threshold);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const X = (v) => m.l + ((v - x0) / (x1 - x0)) * (W - m.l - m.r);
    const Y = (v) => H - m.b - v * (H - m.t - m.b);
    for (let v = 0; v <= 1.0001; v += 0.2) {
      s.appendChild(svg('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: '#e3e3dd' }));
      s.appendChild(svg('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }, Math.round(v * 100) + '%'));
    }
      for (const r of rows) {
         if (![0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.99].includes(r.threshold)) continue;      // fewer labels so they do not overlap
         s.appendChild(svg('text', { x: X(r.threshold), y: H - m.b + 16, 'text-anchor': 'middle' }, String(r.threshold)));
       }
    s.appendChild(svg('text', { x: (W + m.l) / 2, y: H - 4, 'text-anchor': 'middle' }, 'confidence needed to show a link'));
    function series(key, color) {
      const pts = rows.filter((r) => r[key] !== null).map((r) => X(r.threshold) + ',' + Y(r[key]));
      s.appendChild(svg('polyline', { points: pts.join(' '), fill: 'none', stroke: color, 'stroke-width': 2.5 }));
      for (const r of rows) if (r[key] !== null) s.appendChild(svg('circle', { cx: X(r.threshold), cy: Y(r[key]), r: 3, fill: color }));
    }
    series('precision', '#1e7a46');
    series('coverage', '#2a5fb0');
    if (markerX >= x0 && markerX <= x1) {
      s.appendChild(svg('line', { x1: X(markerX), x2: X(markerX), y1: m.t, y2: H - m.b, stroke: '#a33b2c', 'stroke-dasharray': '4 3' }));
      const nearRight = X(markerX) > W - 110;
         s.appendChild(svg('text', { x: X(markerX) + (nearRight ? -4 : 4), y: m.t + 10, fill: '#a33b2c', 'text-anchor': nearRight ? 'end' : 'start' }, 'your setting'));
    }
    s.appendChild(svg('text', { x: m.l + 8, y: m.t + 12, fill: '#1e7a46' }, 'green: of the links shown, how many are right'));
    s.appendChild(svg('text', { x: m.l + 8, y: m.t + 26, fill: '#2a5fb0' }, 'blue: share of all real links found'));
    return s;
  }

  function calibrationChart(bins) {
    const W = 720, H = 240, m = { l: 44, r: 16, t: 14, b: 38 };
    const s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'chart', role: 'img' });
    const Y = (v) => H - m.b - v * (H - m.t - m.b);
    const bw = (W - m.l - m.r) / bins.length;
    for (let v = 0; v <= 1.0001; v += 0.25) {
      s.appendChild(svg('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: '#e3e3dd' }));
      s.appendChild(svg('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }, Math.round(v * 100) + '%'));
    }
    bins.forEach((b, i) => {
      const x = m.l + i * bw + bw * 0.15;
      s.appendChild(svg('rect', { x, y: Y(b.right), width: bw * 0.7, height: Y(0) - Y(b.right), fill: '#2a5fb0', opacity: 0.8 }));
      const mid = (b.from + Math.min(b.to, 1)) / 2;
      s.appendChild(svg('line', { x1: x - 3, x2: x + bw * 0.7 + 3, y1: Y(mid), y2: Y(mid), stroke: '#a33b2c', 'stroke-width': 2 }));
      s.appendChild(svg('text', { x: x + bw * 0.35, y: H - m.b + 16, 'text-anchor': 'middle' }, b.from.toFixed(2) + '-' + Math.min(b.to, 1).toFixed(2)));
      s.appendChild(svg('text', { x: x + bw * 0.35, y: H - m.b + 29, 'text-anchor': 'middle' }, 'n=' + b.n));
    });
    return s;
  }

  function stat(value, label) {
    const d = h('div', 'stat');
    d.appendChild(h('b', '', value));
    d.appendChild(h('span', '', label));
    return d;
  }

  function renderAccuracy() {
    const box = $('accuracy');
    const M = state.metrics;
    if (!M) return;
    box.replaceChildren();
    const ho = M.heldout;
    const nearest = ho.curve.reduce((a, b) => (Math.abs(b.threshold - state.threshold) < Math.abs(a.threshold - state.threshold) ? b : a));

    box.appendChild(h('p', 'note', 'Measured on the ' + ho.companies + ' held-out companies (' + ho.people.toLocaleString() +
      ' people): the scoring weights were never fitted on these, so this is an honest test.'));
    const cards = h('div', 'cards');
    cards.appendChild(stat(pct(nearest.precision), 'of shown links are right (at about ' + nearest.threshold + ')'));
    cards.appendChild(stat(pct(nearest.coverage), 'of all real links are found'));
    cards.appendChild(stat(String(nearest.wrong_per_1000_people), 'wrong links per 1,000 people'));
    box.appendChild(cards);

    box.appendChild(h('h3', '', 'Precision and coverage against the confidence setting'));
    box.appendChild(h('p', 'note', 'A higher setting gives fewer, safer links. The dashed line follows the slider.'));
    box.appendChild(lineChart(ho.curve, state.threshold));

    box.appendChild(h('h3', '', 'Is the stated confidence honest?'));
    box.appendChild(h('p', 'note', 'Blue bars show how often the model was right in each confidence band; the red tick marks the band centre. Bars close to the tick mean the confidence can be trusted.'));
    box.appendChild(calibrationChart(ho.calibration));

    box.appendChild(h('h3', '', 'By seniority, at the default setting (' + (100 * M.default_tau).toFixed(1) + '%)'));
    const t = h('table');
    const head = h('tr');
    for (const c of ['Level', 'Real links', 'Links shown', 'Right', 'Real links found']) head.appendChild(h('th', '', c));
    t.appendChild(head);
    for (const s of ho.by_seniority) {
      const r = h('tr');
      r.appendChild(h('td', '', s.name));
      r.appendChild(h('td', '', s.true_edges.toLocaleString()));
      r.appendChild(h('td', '', s.edges_given.toLocaleString()));
      r.appendChild(h('td', '', pct(s.precision)));
      r.appendChild(h('td', '', pct(s.found)));
      t.appendChild(r);
    }
    box.appendChild(t);

    box.appendChild(h('h3', '', 'Datasets never seen while building (full test, run in Python)'));
    box.appendChild(h('p', 'note', 'Each row is a freshly generated dataset with a new random seed. The cut-off was chosen on separate validation companies before these were looked at.'));
    const t2 = h('table');
    const head2 = h('tr');
    for (const c of ['Method', 'Links shown', 'Right', 'Real links found', 'Wrong per 1,000 people']) head2.appendChild(h('th', '', c));
    t2.appendChild(head2);
    const rows = [
      ['Simple rule: nearest rank level (baseline)', 'about 20,500', '74.4%', '17.2%', '57.6'],
      ['This model, 95% precision target', '14,037', '96.4%', '16.3%', '6.0'],
      ['This model, 98% precision target (default)', '7,552', '98.7%', '9.0%', '1.2'],
    ];
    for (const row of rows) { const r = h('tr'); row.forEach((c) => r.appendChild(h('td', '', c))); t2.appendChild(r); }
    box.appendChild(t2);
    box.appendChild(h('p', 'note', 'The baseline row comes from the second unseen dataset, the other two from the third. Coverage is low by design: job titles alone cannot say which of ten managers at the same level someone reports to, so the model prefers silence to a guess.'));
  }

  document.addEventListener('DOMContentLoaded', init);
  if (document.readyState !== 'loading' && typeof process !== 'undefined') init();     // lets the Node smoke test start it
})();
