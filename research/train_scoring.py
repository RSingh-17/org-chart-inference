"""Fit the manager-scoring weights offline and write the dbt seed.

    python3 research/scoring_features.py data/full work/features_full.pkl
    python3 research/train_scoring.py work/features_full.pkl dbt/seeds/manager_scoring_weights.csv

Protocol (company number mod 10): 0-2 = TRAIN (weights are fitted here), 3-5 = VALIDATION (the confidence threshold
is chosen here), 6-9 = held out. Final claims are made on freshly generated datasets with new seeds.
Model: conditional logit. Each person picks ONE option among their candidates plus a "nobody" option.
"""
import csv, pickle, sys
import numpy as np
from scipy.optimize import minimize

pkl, out_csv = sys.argv[1], sys.argv[2]
PRECISION_TARGET = 0.98
X, g, y, meta, FE = pickle.load(open(pkl, 'rb'))
cm = np.array([int(m[3][1:]) % 10 for m in meta])
TRAIN, VAL = cm < 3, (cm >= 3) & (cm < 6)


def starts(mask): return np.r_[0, np.nonzero(np.diff(g[mask]))[0] + 1]
def softmax(s, st):
    gl = np.repeat(np.arange(len(st)), np.diff(np.r_[st, len(s)])); e = np.exp(s - np.maximum.reduceat(s, st)[gl])
    return e / np.add.reduceat(e, st)[gl]


def fit(lam=1.0):
    Xt, yt, st = X[TRAIN].astype(np.float64), y[TRAIN], starts(TRAIN)
    gl = np.repeat(np.arange(len(st)), np.diff(np.r_[st, len(Xt)]))
    keep = (np.add.reduceat(yt.astype(int), st) > 0)[gl]                      # people whose right answer is known
    Xk, yk = Xt[keep], yt[keep]; sk = np.r_[0, np.nonzero(np.diff(gl[keep]))[0] + 1]
    def f(w):
        p = softmax(Xk @ w, sk)
        return -np.sum(np.log(np.clip(p[yk == 1], 1e-12, None))) + lam * w @ w, -(Xk.T @ (yk - p)) + 2 * lam * w
    return minimize(f, np.zeros(Xk.shape[1]), jac=True, method='L-BFGS-B', options={'maxiter': 400}).x


def best_per_person(mask, w):
    Xe, ye = X[mask].astype(np.float64), y[mask]; me = [m for m, t in zip(meta, mask) if t]
    st = starts(mask); p = softmax(Xe @ w, st); isnull = np.array([m[2] == 'null' for m in me]); out = []
    for i, a in enumerate(st):
        b = st[i + 1] if i + 1 < len(st) else len(p); idx = np.arange(a, b); c = idx[~isnull[idx]]
        j = c[np.argmax(p[c])]; out.append((p[j], bool(ye[j] == 1)))
    return out


w = fit()
val = best_per_person(VAL, w)
tau = None
for t in np.linspace(0.3, 0.999, 350):
    sel = [r for r in val if r[0] >= t]
    if len(sel) >= 200 and np.mean([r[1] for r in sel]) >= PRECISION_TARGET:
        tau = t; break
with open(out_csv, 'w', newline='') as f:
    f.write('feature,weight\n')
    for name, v in zip(FE, w): f.write(f'{name},{float(v)!r}\n')
print(f'wrote {len(w)} weights to {out_csv}')
print(f'threshold for {PRECISION_TARGET:.0%} precision on the validation companies: {float(tau)!r}')
