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
console.log('all logic tests passed');
