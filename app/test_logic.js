// Run with:  node app/test_logic.js
const assert = require('assert');
const L = require('./logic.js');
const P = (id, n, t, f, r, bc, bp, extra = {}) => ({ id, n, t, f, r, bc, bp, d: 'low', tm: null, ts: 'resolved', ...extra });
const people = [
  P('ceo', 'Ada', 'CEO', null, 0, null, null, { d: 'top', ts: 'root' }),
  P('cto', 'Bo', 'CTO', 'Executive', 1, 'ceo', 0.99, { tm: 'ceo' }),
  P('vp', 'Cy', 'VP of Engineering', 'Engineering', 2, 'cto', 0.98, { tm: 'cto' }),
  P('mgr', 'Di', 'Engineering Manager', 'Engineering', 4, 'vp', 0.80, { tm: 'vp' }),
  P('ic1', 'Ed', 'Software Engineer', 'Engineering', 6, 'mgr', 0.40, { tm: 'mgr' }),
  P('ic2', 'Flo', 'Software Engineer', 'Engineering', 6, 'mgr', 0.99, { tm: 'vp' }),      // confident but WRONG
  P('x', 'Gus', 'Consultant', null, null, null, null, { d: 'title', ts: 'resolved', tm: 'vp' }),
];
// 1. at a high threshold only the confident edges are drawn. 'mgr' has no confident manager but DOES have a
//    confident report ('ic2'), so it is shown as the top of a separate fragment instead of being hidden.
let g = L.buildGraph(people, 0.97);
assert.deepStrictEqual(g.roots, ['ceo', 'mgr']);
assert.deepStrictEqual(g.children.get('ceo'), ['cto']);
assert.deepStrictEqual(g.children.get('mgr'), ['ic2']);
assert.ok(g.placed.has('vp') && g.placed.has('mgr') && g.placed.has('ic2'));
assert.ok(!g.placed.has('ic1') && !g.placed.has('x'));
// 2. lowering the threshold adds edges
g = L.buildGraph(people, 0.5);
assert.deepStrictEqual(g.roots, ['ceo']);
assert.ok(g.placed.has('mgr') && g.placed.has('ic2') && !g.placed.has('ic1'));
g = L.buildGraph(people, 0.3);
assert.ok(g.placed.has('ic1'));
assert.deepStrictEqual(g.unplaced.map(p => p.id), ['x']);
// 3. grading against the truth
let e = L.evaluate(people, 0.97);
assert.strictEqual(e.given, 3); assert.strictEqual(e.correct, 2); assert.strictEqual(e.wrong, 1);   // ic2 is the wrong one
assert.strictEqual(e.trueEdges, 6);
e = L.evaluate(people, 0.3);
assert.strictEqual(e.given, 5); assert.strictEqual(e.correct, 4);
// 4. reasons
assert.strictEqual(L.reasonFor(people[6], 0.9), 'Job title could not be understood');
assert.ok(L.reasonFor(people[3], 0.9).startsWith('Not confident enough'));
assert.strictEqual(L.reasonFor(people[0], 0.9), 'Top of the company');
// 5. search and paths
assert.deepStrictEqual(L.findPeople(people, 'engineering manager').map(p => p.id), ['mgr']);
assert.deepStrictEqual(L.findPeople(people, '   '), []);
g = L.buildGraph(people, 0.3);
assert.deepStrictEqual(L.pathToTop('ic1', g), ['ic1', 'mgr', 'vp', 'cto', 'ceo']);
// 6. a cycle in the data must not hang
const cyc = [P('a', 'A', 'x', 'F', 2, 'b', 0.99), P('b', 'B', 'y', 'F', 3, 'a', 0.99)];
g = L.buildGraph(cyc, 0.5);
assert.strictEqual(g.placed.size, 0);
assert.strictEqual(L.confidenceClass(0.98), 'conf-high'); assert.strictEqual(L.confidenceClass(0.5), 'conf-low');
// 7. visual org chart helpers: descendantCounts, collapseToDepth, edgeConfidenceTier, computeTreeLayout
assert.strictEqual(L.edgeConfidenceTier(0.90), 'high');
assert.strictEqual(L.edgeConfidenceTier(0.75), 'mid');
assert.strictEqual(L.edgeConfidenceTier(0.50), 'low');
assert.ok(L.departmentColor('Engineering').startsWith('#'));
g = L.buildGraph(people, 0.3);
const counts = L.descendantCounts(g);
assert.strictEqual(counts.get('ceo'), 5);
assert.strictEqual(counts.get('mgr'), 2);
const col2 = L.collapseToDepth(g, 2);
assert.ok(col2.has('vp') && !col2.has('ceo') && !col2.has('cto'));
const layout = L.computeTreeLayout(g, col2);
assert.strictEqual(layout.nodes.length, 3); // ceo -> cto -> vp (collapsed)
assert.strictEqual(layout.edges.length, 2);
assert.ok(layout.width > 0 && layout.height > 0);
assert.ok(L.matchPeopleIds(people, 'ada').has('ceo'));
// 8. 2-column spine layout for >= 4 leaf reports
const bigTeam = [
  P('ceo', 'Ada', 'CEO', 'Executive', 0, null, null, { d: 'top', ts: 'root' }),
  P('a', 'A', 'Eng', 'Engineering', 6, 'ceo', 0.9, { tm: 'ceo' }),
  P('b', 'B', 'Eng', 'Engineering', 6, 'ceo', 0.9, { tm: 'ceo' }),
  P('c', 'C', 'Eng', 'Engineering', 6, 'ceo', 0.8, { tm: 'ceo' }),
  P('d', 'D', 'Eng', 'Engineering', 6, 'ceo', 0.8, { tm: 'ceo' }),
];
const bigLayout = L.computeTreeLayout(L.buildGraph(bigTeam, 0.65), new Set());
assert.strictEqual(bigLayout.nodes.length, 5);
assert.ok(bigLayout.edges.some((e) => e.kind === 'spine-branch'));
console.log('all logic tests passed');
