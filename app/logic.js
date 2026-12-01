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

  /** Colour class for a confidence value. */
  function confidenceClass(p) {
    if (p >= 0.97) return 'conf-high';
    if (p >= 0.9) return 'conf-mid';
    return 'conf-low';
  }

  return { RANK_NAMES, isShown, buildGraph, reasonFor, evaluate, findPeople, pathToTop, confidenceClass };
});
