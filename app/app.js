/* Org Chart Inference interactive canvas viewer. Reads precomputed files from ./data. */
(function () {
  'use strict';
  const L = window.OrgLogic;
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const state = {
    index: [],
    metrics: null,
    company: null,
    graph: null,
    descCounts: new Map(),
    layout: null,
    cache: new Map(),
    threshold: 0.65,
    truth: false,
    collapsed: new Set(),
    depthMode: 2,
    depthDirty: false,
    highlight: null,
    highlightQuery: '',
    selected: null,
    tab: 'chart',
    view: { x: 0, y: 0, scale: 1 },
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
  function setStyle(el, props) {
    if (!el || !el.style) return;
    for (const k of Object.keys(props)) el.style[k] = props[k];
  }
  const pct = (x, d = 1) => (x === null || x === undefined ? 'n/a' : (100 * x).toFixed(d) + '%');
  async function getJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error('Could not load ' + url + ' (' + r.status + ')');
    return r.json();
  }

  // ---------- loading & event wiring ----------
  async function init() {
    try {
      const [index, metrics] = await Promise.all([getJSON('data/index.json'), getJSON('data/metrics.json')]);
      state.index = index;
      state.metrics = metrics;
      state.threshold = 0.65;
    } catch (err) {
      setStyle($('tree'), { width: '100%' });
      $('tree').replaceChildren(h('p', 'chart-empty', 'No data found. Run scripts/export_app_data.py first. (' + err.message + ')'));
      return;
    }

    const slider = $('threshold');
    slider.value = String(state.threshold);
    slider.addEventListener('input', () => {
      state.threshold = parseFloat(slider.value);
      updatePresetButtons();
      refresh(true);
    });

    if (document.querySelectorAll) {
      for (const btn of document.querySelectorAll('.preset-btn')) {
        btn.addEventListener('click', () => {
          const val = btn.getAttribute('data-tau');
          state.threshold = val === 'default' ? state.metrics.default_tau : parseFloat(val);
          slider.value = String(state.threshold);
          updatePresetButtons();
          refresh(true);
        });
      }
    }
    updatePresetButtons();

    $('truth').addEventListener('change', (e) => {
      state.truth = e.target.checked;
      refresh(false);
    });
    $('company-search').addEventListener('input', fillCompanies);
    $('company-select').addEventListener('change', (e) => loadCompany(e.target.value));
    $('find').addEventListener('input', renderFind);
    $('unplaced-filter').addEventListener('input', renderUnplaced);

    // Toolbar controls
    $('zoom-in').addEventListener('click', () => zoomBy(1.22));
    $('zoom-out').addEventListener('click', () => zoomBy(1 / 1.22));
    $('zoom-fit').addEventListener('click', fitToViewport);

    $('expand-all').addEventListener('click', () => {
      state.collapsed.clear();
      state.depthDirty = true;
      renderChart();
      fitToViewport();
    });

    $('collapse-all').addEventListener('click', () => {
      state.collapsed = new Set(state.graph ? state.graph.roots : []);
      for (const [id, kids] of state.graph ? state.graph.children : []) {
        if (kids.length) state.collapsed.add(id);
      }
      state.depthDirty = true;
      renderChart();
      fitToViewport();
    });

    $('depth-btn').addEventListener('click', () => {
      if (state.depthDirty) {
        state.depthMode = 2;
      } else {
        state.depthMode = state.depthMode === 2 ? 3 : state.depthMode === 3 ? 1 : 2;
      }
      state.depthDirty = false;
      $('depth-btn').textContent = 'Depth ' + state.depthMode;
      if (state.graph) {
        state.collapsed = L.collapseToDepth(state.graph, state.depthMode);
        renderChart();
        fitToViewport();
      }
    });

    $('highlight-name').addEventListener('input', (e) => {
      state.highlightQuery = (e.target.value || '').trim();
      if (state.highlightQuery && state.graph) {
        const matched = L.matchPeopleIds(state.company.people, state.highlightQuery);
        for (const id of matched) {
          if (state.graph.placed.has(id)) {
            for (const anc of L.pathToTop(id, state.graph)) {
              if (anc !== id) state.collapsed.delete(anc);
            }
          }
        }
        state.depthDirty = true;
      }
      renderChart();
      if (state.highlightQuery && state.layout) {
        const matched = L.matchPeopleIds(state.company.people, state.highlightQuery);
        const firstNode = state.layout.nodes.find((n) => matched.has(n.id));
        if (firstNode) centerOnNode(firstNode.id, Math.max(state.view.scale, 0.75));
      }
    });

    setupPanZoom();

    for (const t of ['chart', 'unplaced', 'accuracy']) {
      $('tab-btn-' + t).addEventListener('click', () => setTab(t));
    }

    fillCompanies();
    renderAccuracy();
    const first = state.index.find((c) => c.edges >= 8) || state.index[0];
    if (first) {
      $('company-select').value = first.id;
      loadCompany(first.id);
    }
  }

  function updatePresetButtons() {
    if (!document.querySelectorAll) return;
    for (const btn of document.querySelectorAll('.preset-btn')) {
      const val = btn.getAttribute('data-tau');
      const target = val === 'default' ? state.metrics.default_tau : parseFloat(val);
      if (Math.abs(state.threshold - target) < 0.006) btn.classList.add('active');
      else btn.classList.remove('active');
    }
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
      try {
        state.cache.set(id, await getJSON('data/companies/' + id + '.json'));
      } catch (err) {
        $('tree').replaceChildren(h('p', 'chart-empty', err.message));
        return;
      }
    }
    state.company = state.cache.get(id);
    state.highlight = null;
    state.selected = null;
    state.highlightQuery = '';
    $('highlight-name').value = '';
    $('find').value = '';
    state.depthMode = 2;
    state.depthDirty = false;
    $('depth-btn').textContent = 'Depth 2';
    const meta = state.index.find((c) => c.id === id);
    $('company-meta').textContent =
      state.company.industry +
      ' | ' +
      state.company.people.length +
      ' people' +
      (meta && meta.heldout ? ' | held-out company' : '');
    refresh(true);
  }

  // ---------- refresh on company / threshold / truth change ----------
  function refresh(resetDepth) {
    $('threshold-label').textContent = (100 * state.threshold).toFixed(1) + '%';
    const legLow = $('leg-low-wrap');
    if (legLow) legLow.hidden = state.threshold >= 0.65;
    if (!state.company) return;

    state.graph = L.buildGraph(state.company.people, state.threshold);
    state.descCounts = L.descendantCounts(state.graph);

    if (resetDepth) {
      state.collapsed = L.collapseToDepth(state.graph, state.depthMode);
      state.depthDirty = false;
    }
    if (state.selected && !state.graph.placed.has(state.selected)) {
      state.selected = null;
    }

    renderChart();
    if (resetDepth) fitToViewport();
    renderInspector();
    renderFind();
    renderUnplaced();
    renderAccuracy();
  }

  function setTab(t) {
    state.tab = t;
    for (const name of ['chart', 'unplaced', 'accuracy']) {
      $('tab-' + name).hidden = name !== t;
      const b = $('tab-btn-' + name);
      if (name === t) b.classList.add('active');
      else b.classList.remove('active');
    }
    if (t === 'chart' && state.layout) fitToViewport();
  }

  // ---------- pan & zoom ----------
  function applyView() {
    const stage = $('tree');
    setStyle(stage, {
      transform: 'translate(' + state.view.x.toFixed(1) + 'px, ' + state.view.y.toFixed(1) + 'px) scale(' + state.view.scale.toFixed(4) + ')',
    });
  }

  function fitToViewport() {
    if (!state.layout || !state.layout.nodes.length) {
      state.view = { x: 0, y: 0, scale: 1 };
      applyView();
      return;
    }
    const vp = $('chart-viewport');
    const vw = vp && vp.clientWidth ? vp.clientWidth : 980;
    const vh = vp && vp.clientHeight ? vp.clientHeight : 620;
    const padTop = 58;
    const padBottom = 48;
    const padSide = 36;
    const availW = Math.max(240, vw - padSide * 2);
    const availH = Math.max(200, vh - padTop - padBottom);
    const s = Math.max(0.04, Math.min(availW / state.layout.width, availH / state.layout.height, 1.05));
    const tx = (vw - state.layout.width * s) / 2;
    const ty = padTop + Math.max(0, (availH - state.layout.height * s) / 2);
    state.view = { x: tx, y: ty, scale: s };
    applyView();
  }

  function zoomBy(factor, cx, cy) {
    const vp = $('chart-viewport');
    const vw = vp && vp.clientWidth ? vp.clientWidth : 980;
    const vh = vp && vp.clientHeight ? vp.clientHeight : 620;
    const px = cx !== undefined ? cx : vw / 2;
    const py = cy !== undefined ? cy : vh / 2;
    const nextScale = Math.max(0.12, Math.min(2.2, state.view.scale * factor));
    const ratio = nextScale / state.view.scale;
    state.view.x = px - (px - state.view.x) * ratio;
    state.view.y = py - (py - state.view.y) * ratio;
    state.view.scale = nextScale;
    applyView();
  }

  function centerOnNode(id, targetScale) {
    if (!state.layout) return;
    const node = state.layout.nodes.find((n) => n.id === id);
    if (!node) return;
    const vp = $('chart-viewport');
    const vw = vp && vp.clientWidth ? vp.clientWidth : 980;
    const vh = vp && vp.clientHeight ? vp.clientHeight : 620;
    const s = targetScale || state.view.scale;
    state.view.scale = s;
    state.view.x = vw / 2 - (node.x + node.w / 2) * s;
    state.view.y = vh / 2 - (node.y + node.h / 2) * s;
    applyView();
  }

  function setupPanZoom() {
    const vp = $('chart-viewport');
    if (!vp) return;
    let dragging = false;
    let startX = 0;
    let startY = 0;
    let origX = 0;
    let origY = 0;

    vp.addEventListener('mousedown', (e) => {
      if (e.button !== 0) return;
      const t = e.target;
      if (t && t.closest && (t.closest('.chart-toolbar') || t.closest('.inspector') || t.closest('.chart-legend') || t.closest('.org-card') || t.closest('.node-badge'))) {
        return;
      }
      dragging = true;
      vp.classList.add('panning');
      startX = e.clientX;
      startY = e.clientY;
      origX = state.view.x;
      origY = state.view.y;
    });

    if (typeof window !== 'undefined' && window.addEventListener) {
      window.addEventListener('mousemove', (e) => {
        if (!dragging) return;
        state.view.x = origX + (e.clientX - startX);
        state.view.y = origY + (e.clientY - startY);
        applyView();
      });
      window.addEventListener('mouseup', () => {
        if (!dragging) return;
        dragging = false;
        vp.classList.remove('panning');
      });
    }

    vp.addEventListener(
      'wheel',
      (e) => {
        if (e.preventDefault) e.preventDefault();
        const rect = vp.getBoundingClientRect ? vp.getBoundingClientRect() : { left: 0, top: 0 };
        const factor = e.deltaY < 0 ? 1.1 : 1 / 1.1;
        zoomBy(factor, e.clientX - rect.left, e.clientY - rect.top);
      },
      { passive: false }
    );
  }

  // ---------- visual org chart renderer ----------
  function personLabel(p) {
    return p ? p.n + ' (' + (p.t || 'no title') + ')' : 'nobody in the data';
  }

  function renderChart() {
    const g = state.graph;
    const people = state.company.people;
    const stage = $('tree');
    stage.replaceChildren();

    const shown = people.filter((p) => L.isShown(p, state.threshold)).length;
    let text = shown + ' links shown among ' + people.length + ' people; ' + g.placed.size + ' people appear in the chart.';
    if (state.truth) {
      const e = L.evaluate(people, state.threshold);
      text +=
        ' Graded against truth: ' +
        e.correct +
        ' correct, ' +
        e.wrong +
        ' wrong' +
        (e.precision === null ? '' : ' (' + pct(e.precision) + ' right)') +
        '; ' +
        pct(e.coverage) +
        ' of real links found.';
    }
    $('summary').textContent = text;

    if (!g.roots.length) {
      state.layout = null;
      setStyle(stage, { width: '100%', height: '100%' });
      stage.appendChild(h('p', 'chart-empty', 'No links are confident enough at this level. Lower the confidence slider.'));
      applyView();
      return;
    }

    const layout = L.computeTreeLayout(g, state.collapsed);
    state.layout = layout;
    setStyle(stage, { width: layout.width + 'px', height: layout.height + 'px' });

    const matchedIds = state.highlightQuery ? L.matchPeopleIds(people, state.highlightQuery) : new Set();
    const hasSearch = Boolean(state.highlightQuery);

    // 1. SVG curved Bezier edges
    const edgeSvg = svg('svg', {
      class: 'chart-edges',
      width: layout.width,
      height: layout.height,
      viewBox: '0 0 ' + layout.width + ' ' + layout.height,
    });
    const pillsFrag = h('div', 'edge-pills-layer');

    for (const edge of layout.edges) {
      if (edge.kind === 'spine-trunk') {
        const dy = edge.y2 - edge.y1;
        const dPath =
          'M ' +
          edge.x1.toFixed(1) +
          ' ' +
          edge.y1.toFixed(1) +
          ' C ' +
          edge.x1.toFixed(1) +
          ' ' +
          (edge.y1 + dy * 0.55).toFixed(1) +
          ', ' +
          edge.x2.toFixed(1) +
          ' ' +
          (edge.y2 - dy * 0.45).toFixed(1) +
          ', ' +
          edge.x2.toFixed(1) +
          ' ' +
          edge.y2.toFixed(1);
        edgeSvg.appendChild(svg('path', { d: dPath, class: 'edge-path spine-rail' }));
        continue;
      }

      if (edge.kind === 'spine-rail') {
        const dPath = 'M ' + edge.x1.toFixed(1) + ' ' + edge.y1.toFixed(1) + ' L ' + edge.x2.toFixed(1) + ' ' + edge.y2.toFixed(1);
        edgeSvg.appendChild(svg('path', { d: dPath, class: 'edge-path spine-rail' }));
        continue;
      }

      const p = edge.person;
      const tier = L.edgeConfidenceTier(p.bp);
      const isWrong = state.truth && p.bc !== p.tm;
      const isFocus = state.selected === edge.to || state.selected === edge.from;
      const isDim = hasSearch && !matchedIds.has(edge.to) && !matchedIds.has(edge.from);

      let cls = 'edge-path tier-' + tier;
      if (isWrong) cls += ' edge-wrong';
      if (isFocus) cls += ' edge-focus';
      else if (isDim) cls += ' dimmed';

      let px;
      let py;
      if (edge.kind === 'spine-branch') {
        const dPath = 'M ' + edge.x1.toFixed(1) + ' ' + edge.y1.toFixed(1) + ' L ' + edge.x2.toFixed(1) + ' ' + edge.y2.toFixed(1);
        edgeSvg.appendChild(svg('path', { d: dPath, class: cls }));
        px = (edge.x1 + edge.x2) / 2;
        py = edge.y1;
      } else {
        const dy = edge.y2 - edge.y1;
        const c1y = edge.y1 + dy * 0.52;
        const c2y = edge.y2 - dy * 0.48;
        const dPath =
          'M ' +
          edge.x1.toFixed(1) +
          ' ' +
          edge.y1.toFixed(1) +
          ' C ' +
          edge.x1.toFixed(1) +
          ' ' +
          c1y.toFixed(1) +
          ', ' +
          edge.x2.toFixed(1) +
          ' ' +
          c2y.toFixed(1) +
          ', ' +
          edge.x2.toFixed(1) +
          ' ' +
          edge.y2.toFixed(1);
        edgeSvg.appendChild(svg('path', { d: dPath, class: cls }));

        // Position percentage pill along the cubic Bezier at t = 0.66
        const t = 0.66;
        const mt = 1 - t;
        px = mt * mt * mt * edge.x1 + 3 * mt * mt * t * edge.x1 + 3 * mt * t * t * edge.x2 + t * t * t * edge.x2;
        py = mt * mt * mt * edge.y1 + 3 * mt * mt * t * c1y + 3 * mt * t * t * c2y + t * t * t * edge.y2;
      }

      const pill = h('span', 'edge-pill tier-' + tier + (isWrong ? ' edge-wrong' : '') + (isDim ? ' dimmed' : ''), Math.round(p.bp * 100) + '%');
      setStyle(pill, { left: px.toFixed(1) + 'px', top: py.toFixed(1) + 'px' });
      pillsFrag.appendChild(pill);
    }
    stage.appendChild(edgeSvg);
    stage.appendChild(pillsFrag);

    // 2. Person cards
    const nodesLayer = h('div', 'chart-nodes');
    for (const pos of layout.nodes) {
      nodesLayer.appendChild(renderNode(pos, g, matchedIds, hasSearch));
    }
    stage.appendChild(nodesLayer);
    applyView();
  }

  function renderNode(pos, g, matchedIds, hasSearch) {
    const id = pos.id;
    const p = g.byId.get(id);
    const kids = g.children.get(id) || [];
    const hasParent = g.parent.has(id);
    const deptColor = L.departmentColor(p.f);
    const orgCount = state.descCounts.get(id) || 0;

    const wrap = h('div', 'node org-node');
    wrap.id = 'n-' + id;
    setStyle(wrap, { left: pos.x.toFixed(1) + 'px', top: pos.y.toFixed(1) + 'px' });

    const card = h('div', 'card org-card ' + (hasParent ? L.confidenceClass(p.bp) : 'root-card'));
    setStyle(card, { borderLeftColor: deptColor });
    if (state.selected === id) card.classList.add('selected');
    if (state.highlight === id || matchedIds.has(id)) card.classList.add('highlight');
    else if (hasSearch) card.classList.add('dimmed');

    if (state.truth && hasParent) {
      if (p.bc === p.tm) {
        card.classList.add('truth-ok');
        card.appendChild(h('span', 'truth-tag ok', '✓'));
      } else {
        card.classList.add('truth-bad');
        card.appendChild(h('span', 'truth-tag bad', '✕'));
      }
    }

    const nameEl = h('div', 'name', p.n);
    nameEl.title = p.n;
    const titleEl = h('div', 'title', p.t || 'No title');
    titleEl.title = p.t || 'No title';
    const deptLabel = p.f || 'General';
    const deptText = orgCount > 0 ? deptLabel + ' \u00b7 ' + orgCount + ' in org' : deptLabel;
    const deptEl = h('div', 'dept-line', deptText);
    setStyle(deptEl, { color: deptColor });

    card.appendChild(nameEl);
    card.appendChild(titleEl);
    card.appendChild(deptEl);

    card.addEventListener('click', (e) => {
      if (e && e.stopPropagation) e.stopPropagation();
      state.selected = id;
      state.highlight = id;
      renderChart();
      renderInspector();
    });

    wrap.appendChild(card);

    if (kids.length) {
      const collapsed = state.collapsed.has(id);
      const badge = h(
        'button',
        'node-badge ' + (collapsed ? 'collapsed' : 'expanded'),
        collapsed ? '+' + orgCount : '\u2212'
      );
      badge.title = collapsed ? 'Expand ' + orgCount + ' people' : 'Collapse subtree';
      badge.addEventListener('click', (e) => {
        if (e && e.stopPropagation) e.stopPropagation();
        if (state.collapsed.has(id)) state.collapsed.delete(id);
        else state.collapsed.add(id);
        state.depthDirty = true;
        renderChart();
      });
      wrap.appendChild(badge);
    }

    return wrap;
  }

  // ---------- inspector drawer ----------
  function renderInspector() {
    const box = $('inspector');
    if (!box) return;
    if (!state.selected || !state.graph || !state.graph.byId.has(state.selected)) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    const id = state.selected;
    const p = state.graph.byId.get(id);
    const kids = state.graph.children.get(id) || [];
    const orgCount = state.descCounts.get(id) || 0;
    const hasParent = state.graph.parent.has(id);

    box.hidden = false;
    box.replaceChildren();

    const head = h('div', 'insp-head');
    const info = h('div');
    info.appendChild(h('div', 'insp-name', p.n));
    info.appendChild(h('div', 'insp-title', p.t || 'No title'));
    head.appendChild(info);
    const closeBtn = h('button', 'insp-close', '\u00d7');
    closeBtn.title = 'Close inspector';
    closeBtn.addEventListener('click', () => {
      state.selected = null;
      renderChart();
      renderInspector();
    });
    head.appendChild(closeBtn);
    box.appendChild(head);

    const chips = h('div', 'insp-chips');
    if (p.f) chips.appendChild(h('span', 'chip', p.f));
    if (p.r !== null && p.r !== undefined) chips.appendChild(h('span', 'chip', L.RANK_NAMES[p.r] || ''));
    if (orgCount > 0) chips.appendChild(h('span', 'chip', orgCount + ' in org (' + kids.length + ' direct)'));
    box.appendChild(chips);

    // Manager section
    const mgrSec = h('div', 'insp-sec');
    mgrSec.appendChild(h('h4', '', 'Reporting line'));
    if (hasParent) {
      const m = state.graph.byId.get(p.bc);
      const tier = L.edgeConfidenceTier(p.bp);
      const confBadge = h('span', 'chip conf-' + tier, Math.round(p.bp * 100) + '% confident');
      mgrSec.appendChild(confBadge);
      const mBtn = h('button', 'insp-link', 'Reports to: ' + personLabel(m));
      mBtn.addEventListener('click', () => focusPerson(m.id));
      mgrSec.appendChild(mBtn);
    } else {
      mgrSec.appendChild(h('p', 'note', p.d === 'top' ? 'Top of the company.' : L.reasonFor(p, state.threshold) + '.'));
    }
    if (state.truth && p.ts === 'resolved') {
      const tm = state.graph.byId.get(p.tm);
      if (hasParent && p.bc === p.tm) {
        mgrSec.appendChild(h('div', 'badge-ok', 'Truth check: Correct manager'));
      } else {
        mgrSec.appendChild(h('div', 'badge-bad', 'Truth check: Really reports to ' + personLabel(tm)));
      }
    } else if (state.truth && p.ts === 'manager_not_in_data') {
      mgrSec.appendChild(h('div', 'note', 'Truth: Real manager is not in dataset.'));
    }
    box.appendChild(mgrSec);

    // Actions
    const actions = h('div', 'insp-actions');
    const centerBtn = h('button', 'small', 'Center view');
    centerBtn.addEventListener('click', () => centerOnNode(id, Math.max(state.view.scale, 0.85)));
    actions.appendChild(centerBtn);

    if (kids.length) {
      const isCol = state.collapsed.has(id);
      const togBtn = h('button', 'small', isCol ? 'Expand (+' + orgCount + ')' : 'Collapse');
      togBtn.addEventListener('click', () => {
        if (state.collapsed.has(id)) state.collapsed.delete(id);
        else state.collapsed.add(id);
        state.depthDirty = true;
        renderChart();
        renderInspector();
      });
      actions.appendChild(togBtn);
    }
    box.appendChild(actions);

    // Direct reports
    if (kids.length) {
      const kidSec = h('div', 'insp-sec');
      kidSec.appendChild(h('h4', '', 'Direct reports (' + kids.length + ')'));
      for (const kId of kids.slice(0, 15)) {
        const kp = state.graph.byId.get(kId);
        const btn = h('button', 'insp-link', kp.n + ' \u2014 ' + (kp.t || 'No title') + ' (' + Math.round(kp.bp * 100) + '%)');
        btn.addEventListener('click', () => focusPerson(kId));
        kidSec.appendChild(btn);
      }
      if (kids.length > 15) kidSec.appendChild(h('p', 'note', 'Showing 15 of ' + kids.length + ' direct reports.'));
      box.appendChild(kidSec);
    }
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
    if (!state.graph.placed.has(id)) {
      setTab('unplaced');
      $('unplaced-filter').value = state.graph.byId.get(id).n;
      renderUnplaced();
      return;
    }
    if (state.tab !== 'chart') setTab('chart');
    for (const anc of L.pathToTop(id, state.graph)) {
      if (anc !== id) state.collapsed.delete(anc);
    }
    state.depthDirty = true;
    state.highlight = id;
    state.selected = id;
    renderChart();
    renderInspector();
    centerOnNode(id, Math.max(state.view.scale, 0.85));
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
      if (![0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.99].includes(r.threshold)) continue;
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

    box.appendChild(
      h(
        'p',
        'note',
        'Measured on the ' +
          ho.companies +
          ' held-out companies (' +
          ho.people.toLocaleString() +
          ' people): the scoring weights were never fitted on these, so this is an honest test.'
      )
    );
    const cards = h('div', 'cards');
    cards.appendChild(stat(pct(nearest.precision), 'of shown links are right (at about ' + nearest.threshold + ')'));
    cards.appendChild(stat(pct(nearest.coverage), 'of all real links are found'));
    cards.appendChild(stat(String(nearest.wrong_per_1000_people), 'wrong links per 1,000 people'));
    box.appendChild(cards);

    box.appendChild(h('h3', '', 'Precision and coverage against the confidence setting'));
    box.appendChild(h('p', 'note', 'A higher setting gives fewer, safer links. The dashed line follows the slider.'));
    box.appendChild(lineChart(ho.curve, state.threshold));

    box.appendChild(h('h3', '', 'Is the stated confidence honest?'));
    box.appendChild(
      h(
        'p',
        'note',
        'Blue bars show how often the model was right in each confidence band; the red tick marks the band centre. Bars close to the tick mean the confidence can be trusted.'
      )
    );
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
    box.appendChild(
      h(
        'p',
        'note',
        'Each row is a freshly generated dataset with a new random seed. The cut-off was chosen on separate validation companies before these were looked at.'
      )
    );
    const t2 = h('table');
    const head2 = h('tr');
    for (const c of ['Method', 'Links shown', 'Right', 'Real links found', 'Wrong per 1,000 people']) head2.appendChild(h('th', '', c));
    t2.appendChild(head2);
    const rows = [
      ['Simple rule: nearest rank level (baseline)', 'about 20,500', '74.4%', '17.2%', '57.6'],
      ['This model, 95% precision target', '14,037', '96.4%', '16.3%', '6.0'],
      ['This model, 98% precision target (default)', '7,552', '98.7%', '9.0%', '1.2'],
    ];
    for (const row of rows) {
      const r = h('tr');
      row.forEach((c) => r.appendChild(h('td', '', c)));
      t2.appendChild(r);
    }
    box.appendChild(t2);
    box.appendChild(
      h(
        'p',
        'note',
        'The baseline row comes from the second unseen dataset, the other two from the third. Coverage is low by design: job titles alone cannot say which of ten managers at the same level someone reports to, so the model prefers silence to a guess.'
      )
    );
  }

  document.addEventListener('DOMContentLoaded', init);
  if (document.readyState !== 'loading' && typeof process !== 'undefined') init();
})();
