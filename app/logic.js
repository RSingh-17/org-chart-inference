/* Pure logic for the org-chart viewer (no DOM), so it can be tested with Node.
   A person looks like: {id, n: name, t: title, f: function, r: rank, bc: best candidate id, bp: its confidence,
                         d: decision code, tm: true manager id, ts: truth status} */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.OrgLogic = factory();
})(typeof self !== 'undefined' ? self : this, function () {

  const RANK_NAMES = {0: 'Top of company', 1: 'C-level', 2: 'VP / Head', 3: 'Director', 4: 'Manager', 5: 'Lead / Senior IC', 6: 'IC', 7: 'Junior'};

  /** An edge is SHOWN when the best guess is at least `threshold` confident. */
  function isShown(p, threshold) {
    return !!(p.bc && p.bp !== null && p.bp !== undefined && p.bp >= threshold);
  }

  /** Build the org chart for a company at a confidence threshold. */
  function buildGraph(people, threshold) {
    const byId = new Map(people.map(p => [p.id, p]));
    const parent = new Map();
    const children = new Map();
    for (const p of people) {
      if (isShown(p, threshold) && byId.has(p.bc) && p.bc !== p.id) {
        parent.set(p.id, p.bc);
        if (!children.has(p.bc)) children.set(p.bc, []);
        children.get(p.bc).push(p.id);
      }
    }
    const order = (a, b) => {
      const pa = byId.get(a), pb = byId.get(b);
      return (pa.r ?? 99) - (pb.r ?? 99) || pa.n.localeCompare(pb.n);
    };
    for (const list of children.values()) list.sort(order);

    // Roots: the top of company, plus anyone who has people under them but no shown manager.
    const roots = people.filter(p => !parent.has(p.id) && (children.has(p.id) || p.r === 0)).map(p => p.id).sort(order);

    // Walk down from the roots; anything never reached is "not placed".
    const placed = new Set();
    const stack = [...roots];
    while (stack.length) {
      const id = stack.pop();
      if (placed.has(id)) continue;
      placed.add(id);
      for (const c of children.get(id) || []) stack.push(c);
    }
    const unplaced = people.filter(p => !placed.has(p.id));
    return { byId, parent, children, roots, placed, unplaced };
  }

  /** Why a person has no shown manager at this threshold. */
  function reasonFor(p, threshold) {
    if (p.d === 'top') return 'Top of the company';
    if (p.d === 'title') return 'Job title could not be understood';
    if (p.d === 'nocand') return 'No possible managers found';
    if (p.bc && p.bp !== null && p.bp < threshold) return 'Not confident enough (best guess ' + Math.round(p.bp * 100) + '%)';
    return 'No confident manager';
  }

  /** Grade the shown edges against the hidden truth. */
  function evaluate(people, threshold) {
    let given = 0, correct = 0, trueEdges = 0;
    for (const p of people) {
      if (p.ts === 'resolved') trueEdges++;
      if (isShown(p, threshold)) {
        given++;
        if (p.bc === p.tm) correct++;
      }
    }
    return { given, correct, wrong: given - correct, trueEdges,
             precision: given ? correct / given : null, coverage: trueEdges ? correct / trueEdges : null };
  }

  /** "who runs the data team?" -> people whose title or function contains every word typed. */
  function findPeople(people, query) {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return people.filter(p => {
      const hay = ((p.t || '') + ' ' + (p.f || '')).toLowerCase();
      return words.every(w => hay.includes(w));
    }).sort((a, b) => (a.r ?? 99) - (b.r ?? 99)).slice(0, 25);
  }

  /** Ids from a person up to the top of their chain (to highlight and expand). */
  function pathToTop(id, graph) {
    const path = [];
    const seen = new Set();
    let cur = id;
    while (cur && !seen.has(cur)) {
      path.push(cur);
      seen.add(cur);
      cur = graph.parent.get(cur);
    }
    return path;
  }

  /** Colour class for a confidence value (legacy 97/90 bands). */
  function confidenceClass(p) {
    if (p >= 0.97) return 'conf-high';
    if (p >= 0.9) return 'conf-mid';
    return 'conf-low';
  }

  /** Edge confidence tier matching the visual org chart legend (>=85%, 65-84%, <65%). */
  function edgeConfidenceTier(p) {
    if (p >= 0.85) return 'high';
    if (p >= 0.65) return 'mid';
    return 'low';
  }

  const DEPT_COLORS = {
    Executive: '#334155',
    Engineering: '#2563eb',
    IT: '#1d4ed8',
    Data: '#7c3aed',
    Product: '#6366f1',
    Design: '#db2777',
    Sales: '#16a34a',
    'Customer Success': '#059669',
    Marketing: '#ea580c',
    Finance: '#0d9488',
    Legal: '#475569',
    Security: '#b91c1c',
    Operations: '#0284c7',
    Support: '#0891b2',
    People: '#9333ea',
  };

  function departmentColor(fn) {
    return (fn && DEPT_COLORS[fn]) || '#64748b';
  }

  /** Total descendant count under each node in the graph. */
  function descendantCounts(graph) {
    const counts = new Map();
    const visiting = new Set();
    function count(id) {
      if (counts.has(id)) return counts.get(id);
      if (visiting.has(id)) return 0;
      visiting.add(id);
      let total = 0;
      for (const c of graph.children.get(id) || []) {
        total += 1 + count(c);
      }
      visiting.delete(id);
      counts.set(id, total);
      return total;
    }
    for (const r of graph.roots) count(r);
    for (const id of graph.placed) count(id);
    return counts;
  }

  /** Build a collapsed Set so depths 0..maxDepth are visible and nodes at depth >= maxDepth are collapsed. */
  function collapseToDepth(graph, maxDepth) {
    const collapsed = new Set();
    const seen = new Set();
    const queue = graph.roots.map((id) => ({ id, depth: 0 }));
    while (queue.length) {
      const { id, depth } = queue.shift();
      if (seen.has(id)) continue;
      seen.add(id);
      const kids = graph.children.get(id) || [];
      if (!kids.length) continue;
      if (depth >= maxDepth) {
        collapsed.add(id);
      }
      for (const c of kids) queue.push({ id: c, depth: depth + 1 });
    }
    return collapsed;
  }

  /** Find matching person IDs by name, title, or department for live canvas highlighting. */
  function matchPeopleIds(people, query) {
    const words = (query || '').toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return new Set();
    const matched = new Set();
    for (const p of people) {
      const hay = ((p.n || '') + ' ' + (p.t || '') + ' ' + (p.f || '')).toLowerCase();
      if (words.every((w) => hay.includes(w))) matched.add(p.id);
    }
    return matched;
  }

  /** Compute tidy top-down (x, y) coordinates for all visible nodes and edges.
   *  When a parent has >= 4 leaf/collapsed children, packs those leaves into a neat 2-column
   *  spine block so wide teams stay compact and readable without clipping. */
  function computeTreeLayout(graph, collapsed, opts = {}) {
    const cardW = opts.cardW ?? 186;
    const cardH = opts.cardH ?? 68;
    const hGap = opts.hGap ?? 18;
    const vGap = opts.vGap ?? 66;
    const spineGap = opts.spineGap ?? 88;
    const stackRowGap = opts.stackRowGap ?? 16;
    const rootGap = opts.rootGap ?? 48;
    const rowGap = opts.rowGap ?? 56;
    const padX = opts.padX ?? 44;
    const padY = opts.padY ?? 44;
    const wrapWidth = opts.wrapWidth ?? 2400;

    const widths = new Map();
    const heights = new Map();
    const planMap = new Map(); // id -> { branchKids, stackLeaves }
    const seenMeasure = new Set();

    function stackWidth(n) {
      return n === 1 ? cardW : cardW * 2 + spineGap;
    }
    function stackHeight(n) {
      const rows = Math.ceil(n / 2);
      return rows * cardH + Math.max(0, rows - 1) * stackRowGap;
    }

    function measure(id) {
      if (seenMeasure.has(id)) return { w: cardW, h: cardH };
      seenMeasure.add(id);
      const kids = collapsed.has(id) ? [] : (graph.children.get(id) || []).filter((c) => !seenMeasure.has(c));

      if (!kids.length) {
        planMap.set(id, { branchKids: [], stackLeaves: [] });
        widths.set(id, cardW);
        heights.set(id, cardH);
        return { w: cardW, h: cardH };
      }

      // Check which kids themselves will render visible children
      const hasVisibleGrandkids = (k) => !collapsed.has(k) && (graph.children.get(k) || []).some((gc) => !seenMeasure.has(gc));
      const leafKids = [];
      const branchKids = [];
      for (const k of kids) {
        if (hasVisibleGrandkids(k)) branchKids.push(k);
        else leafKids.push(k);
      }

      // Pack leaves into a 2-col spine block if there are >= 4 leaves; otherwise keep classic horizontal row
      const useStack = leafKids.length >= 4;
      const rowKids = useStack ? branchKids : kids;
      const stackLeaves = useStack ? leafKids : [];
      planMap.set(id, { branchKids: rowKids, stackLeaves });

      let sumW = 0;
      let maxChildH = 0;
      const blocks = [];
      for (const k of rowKids) {
        const m = measure(k);
        blocks.push(m);
      }
      if (stackLeaves.length) {
        for (const lk of stackLeaves) {
          seenMeasure.add(lk);
          planMap.set(lk, { branchKids: [], stackLeaves: [] });
          widths.set(lk, cardW);
          heights.set(lk, cardH);
        }
        blocks.push({ w: stackWidth(stackLeaves.length), h: stackHeight(stackLeaves.length) });
      }
      for (let i = 0; i < blocks.length; i++) {
        sumW += blocks[i].w + (i > 0 ? hGap : 0);
        if (blocks[i].h > maxChildH) maxChildH = blocks[i].h;
      }

      const w = Math.max(cardW, sumW);
      const h = cardH + vGap + maxChildH;
      widths.set(id, w);
      heights.set(id, h);
      return { w, h };
    }

    const rootDims = graph.roots.map((r) => ({ id: r, ...measure(r) }));
    const nodes = [];
    const edges = [];
    const posById = new Map();

    function place(id, leftX, topY, depth) {
      const sw = widths.get(id) || cardW;
      const x = leftX + (sw - cardW) / 2;
      const y = topY;
      const node = { id, x, y, w: cardW, h: cardH, depth };
      nodes.push(node);
      posById.set(id, node);

      const plan = planMap.get(id) || { branchKids: [], stackLeaves: [] };
      const { branchKids, stackLeaves } = plan;
      if (!branchKids.length && !stackLeaves.length) return;

      const blocks = branchKids.map((k) => ({ type: 'branch', id: k, w: widths.get(k) || cardW }));
      if (stackLeaves.length) {
        blocks.push({ type: 'stack', leaves: stackLeaves, w: stackWidth(stackLeaves.length) });
      }

      const totalW = blocks.reduce((acc, b, idx) => acc + b.w + (idx > 0 ? hGap : 0), 0);
      let cursor = leftX + (sw - totalW) / 2;
      const childY = y + cardH + vGap;
      const parentBottomX = x + cardW / 2;
      const parentBottomY = y + cardH;

      for (const blk of blocks) {
        if (blk.type === 'branch') {
          place(blk.id, cursor, childY, depth + 1);
          const childPos = posById.get(blk.id);
          edges.push({
            kind: 'curve',
            from: id,
            to: blk.id,
            x1: parentBottomX,
            y1: parentBottomY,
            x2: childPos.x + cardW / 2,
            y2: childPos.y,
            person: graph.byId.get(blk.id),
          });
          cursor += blk.w + hGap;
        } else {
          // 2-column spine block
          const spineX = cursor + cardW + spineGap / 2;
          const spineTopY = childY - Math.round(vGap * 0.35);
          // Connect parent bottom center to top of spine
          edges.push({
            kind: 'spine-trunk',
            from: id,
            to: blk.leaves[0],
            x1: parentBottomX,
            y1: parentBottomY,
            x2: spineX,
            y2: spineTopY,
            person: null,
          });
          let lastMidY = spineTopY;
          for (let i = 0; i < blk.leaves.length; i++) {
            const lid = blk.leaves[i];
            const row = Math.floor(i / 2);
            const col = i % 2;
            const lx = col === 0 ? cursor : cursor + cardW + spineGap;
            const ly = childY + row * (cardH + stackRowGap);
            const lNode = { id: lid, x: lx, y: ly, w: cardW, h: cardH, depth: depth + 1 };
            nodes.push(lNode);
            posById.set(lid, lNode);
            const midY = ly + cardH / 2;
            if (midY > lastMidY) lastMidY = midY;
            edges.push({
              kind: 'spine-branch',
              from: id,
              to: lid,
              x1: spineX,
              y1: midY,
              x2: col === 0 ? lx + cardW : lx,
              y2: midY,
              side: col === 0 ? 'left' : 'right',
              person: graph.byId.get(lid),
            });
          }
          edges.push({
            kind: 'spine-rail',
            from: id,
            x1: spineX,
            y1: spineTopY,
            x2: spineX,
            y2: lastMidY,
            person: null,
          });
          cursor += blk.w + hGap;
        }
      }
    }

    // Group roots into rows only if there are many roots (>4) and total width gets wide.
    const shouldWrap = rootDims.length > 4;
    let curX = padX;
    let curY = padY;
    let rowMaxH = 0;
    let maxRight = padX;
    let maxBottom = padY;

    for (let i = 0; i < rootDims.length; i++) {
      const rd = rootDims[i];
      if (shouldWrap && i > 0 && curX + rd.w > wrapWidth) {
        curX = padX;
        curY += rowMaxH + rowGap;
        rowMaxH = 0;
      }
      place(rd.id, curX, curY, 0);
      curX += rd.w + rootGap;
      if (rd.h > rowMaxH) rowMaxH = rd.h;
      if (curX - rootGap + padX > maxRight) maxRight = curX - rootGap + padX;
      if (curY + rd.h + padY > maxBottom) maxBottom = curY + rd.h + padY;
    }

    return { nodes, edges, width: Math.max(400, maxRight), height: Math.max(300, maxBottom) };
  }

  return {
    RANK_NAMES,
    isShown,
    buildGraph,
    reasonFor,
    evaluate,
    findPeople,
    pathToTop,
    confidenceClass,
    edgeConfidenceTier,
    departmentColor,
    descendantCounts,
    collapseToDepth,
    matchPeopleIds,
    computeTreeLayout,
  };
});
