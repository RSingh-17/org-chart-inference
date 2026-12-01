// Smoke test: runs app.js against the real data files with a tiny stand-in for the browser.
// Run with:  node app/test_app_smoke.js   (after scripts/export_app_data.py has created app/data)
const fs = require('fs'), path = require('path'), assert = require('assert');
const registry = new Map();
class El {
  constructor(tag) { this.tagName = tag; this.children = []; this._text = ''; this.attrs = {}; this.listeners = {}; this._cls = new Set(); this._id = ''; this.hidden = false; this.value = ''; this.checked = false; }
  get id() { return this._id; } set id(v) { this._id = v; registry.set(v, this); }
  get className() { return [...this._cls].join(' '); } set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get classList() { const s = this._cls; return { add: (c) => s.add(c), remove: (c) => s.delete(c), contains: (c) => s.has(c) }; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(...cs) { this.children = []; cs.forEach((c) => this.appendChild(c)); }
  set textContent(t) { this.children = []; this._text = String(t); } get textContent() { return this._text + this.children.map((c) => c.textContent).join(''); }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); }
  fire(ev, extra) { for (const fn of this.listeners[ev] || []) fn({ target: this, ...extra }); }
  scrollIntoView() { this.scrolled = true; }
  count(pred) { return (pred(this) ? 1 : 0) + this.children.reduce((n, c) => n + c.count(pred), 0); }
}
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
for (const m of html.matchAll(/id="([^"]+)"/g)) { const e = new El('x'); e.id = m[1]; }
global.document = { getElementById: (id) => registry.get(id) || null, createElement: (t) => new El(t), createElementNS: (ns, t) => new El(t),
                    addEventListener() {}, readyState: 'complete' };
global.window = { OrgLogic: require('./logic.js') };
global.fetch = async (url) => {
  const f = path.join(__dirname, url);
  if (!fs.existsSync(f)) return { ok: false, status: 404, json: async () => ({}) };
  return { ok: true, status: 200, json: async () => JSON.parse(fs.readFileSync(f, 'utf8')) };
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  require('./app.js');
  await sleep(400);
  const $ = (id) => registry.get(id);
  assert.ok($('company-select').children.length > 100, 'companies listed');
  const nodes = () => $('tree').count((e) => e._cls.has('node'));
  const n0 = nodes();
  assert.ok(n0 > 3, 'chart has nodes: ' + n0);
  console.log('first company:', $('company-meta').textContent);
  console.log('summary:', $('summary').textContent);
  // lower the threshold -> more people appear
  $('threshold').value = '0.5'; $('threshold').fire('input');
  const n1 = nodes(); assert.ok(n1 >= n0, 'more nodes at lower threshold: ' + n0 + ' -> ' + n1);
  console.log('nodes at 97%:', n0, ' at 50%:', n1);
  // truth overlay
  $('truth').checked = true; $('truth').fire('change', { target: { checked: true } });
  console.log('graded summary:', $('summary').textContent);
  assert.ok($('tree').count((e) => e._cls.has('truth-bad') || e._cls.has('truth-ok')) > 0, 'overlay marks nodes');
  // search
  $('find').value = 'head'; $('find').fire('input');
  console.log('find "head" answers:', $('find-results').children.length);
  const ans = $('find-results').children.find((c) => c._cls.has('answer'));
  if (ans) ans.fire('click');
  // tabs, unplaced, accuracy
  $('tab-btn-unplaced').fire('click'); assert.strictEqual($('tab-unplaced').hidden, false); assert.strictEqual($('tab-chart').hidden, true);
  assert.ok($('unplaced-list').children.length > 0, 'unplaced list filled');
  $('unplaced-filter').value = 'consultant'; $('unplaced-filter').fire('input');
  $('tab-btn-accuracy').fire('click');
  const acc = $('accuracy').textContent;
  assert.ok(acc.includes('held-out') && acc.includes('Precision and coverage'), 'accuracy rendered');
  assert.ok($('accuracy').count((e) => e.tagName === 'polyline') === 2, 'two chart lines');
  // collapse / expand
  $('tab-btn-chart').fire('click'); $('collapse-all').fire('click'); const nc = nodes(); $('expand-all').fire('click');
  assert.ok(nc <= nodes(), 'collapse hides nodes: ' + nc + ' vs ' + nodes());
  // pick a different company through the search box
  $('company-search').value = 'cobalt'; $('company-search').fire('input');
  assert.ok($('company-select').children.length >= 1);
  // switch company
  $('company-select').fire('change', { target: { value: 'c0100' } }); await sleep(100);
  console.log('after switching:', $('company-meta').textContent);
  console.log('SMOKE TEST PASSED');
  process.exit(0);
})().catch((e) => { console.error('FAILED:', e); process.exit(1); });
