"""Grade the scoring model on a dataset that was never used for fitting or choosing anything.

    python3 -m orgchart.generator.build --n-companies 300 --seed 2024 --out work/unseen
    python3 research/scoring_features.py work/unseen work/unseen.pkl
    python3 research/eval_unseen.py work/unseen.pkl work/unseen dbt/seeds/manager_scoring_weights.csv 0.9709598853868195

Prints precision, coverage and wrong links per 1,000 people for the model and for a simple baseline
(nearest rank level, only when exactly one candidate sits there).
"""
import csv, pickle, sys
import numpy as np

pkl, root, weights_csv, tau = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
X, g, y, meta, FE = pickle.load(open(pkl, 'rb'))
W = {r['feature']: float(r['weight']) for r in csv.DictReader(open(weights_csv))}
w = np.array([W[f] for f in FE])
edges = list(csv.DictReader(open(f'{root}/truth/edges.csv', encoding='utf-8')))
true_edges = sum(e['edge_status'] == 'resolved' for e in edges); people = sum(e['edge_status'] != 'root' for e in edges)

st = np.r_[0, np.nonzero(np.diff(g))[0] + 1]
gl = np.repeat(np.arange(len(st)), np.diff(np.r_[st, len(g)]))
s = X.astype(np.float64) @ w
e = np.exp(s - np.maximum.reduceat(s, st)[gl]); p = e / np.add.reduceat(e, st)[gl]
isnull = np.array([m[2] == 'null' for m in meta]); nearest = X[:, FE.index('nearest')]

given = correct = bgiven = bcorrect = 0
for i, a in enumerate(st):
    b = st[i + 1] if i + 1 < len(st) else len(g)
    cand = [j for j in range(a, b) if not isnull[j]]
    top = max(cand, key=lambda j: p[j])
    if p[top] >= tau:
        given += 1; correct += int(y[top] == 1)
    near = [j for j in cand if nearest[j] == 1]                       # baseline
    pick = near[0] if len(near) == 1 else None
    if not near:
        ex = [j for j in cand if meta[j][2] == 'exec']; ce = [j for j in cand if meta[j][2] == 'ceo']
        pick = ex[0] if len(ex) == 1 else (ce[0] if len(ce) == 1 and not ex else None)
    if pick is not None:
        bgiven += 1; bcorrect += int(y[pick] == 1)

def line(name, n, c):
    print(f'{name:34s} edges {n:>6}  wrong {n - c:>5}  precision {100 * c / max(n, 1):5.1f}%  coverage {100 * c / true_edges:5.1f}%'
          f'  wrong per 1000 people {1000 * (n - c) / people:5.1f}')
print(f'{root}: {people} people, {true_edges} true edges; threshold {tau:.4f}')
line('baseline (nearest rank level)', bgiven, bcorrect)
line('model', given, correct)
