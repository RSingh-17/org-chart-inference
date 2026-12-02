"""Build candidate-pair features for manager scoring (Python reference of the dbt silver/gold logic).

    python3 research/scoring_features.py data/full work/features_full.pkl

Reads bronze + truth CSVs. Truth is used ONLY to create training labels and to grade; the features never use it.
"""
import csv, os, pickle, re, sys
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from orgchart.silver.title_parser import TitleParser
from orgchart.generator import config as C

OWNS = {c: set(f) for c, f in C.EXEC_CLUSTERS.items()}
MON = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
FEATURES = ['ceo_top_exec', 'ceo_top_head', 'ceo_top_other', 'ceo_inner', 'exec_top_head', 'exec_top_other', 'exec_inner',
            'ceo_exec_avail', 'r2', 'r3', 'r4', 'r5', 'r6', 'gap1', 'gap2', 'gap3', 'gap4', 'nearest', 'nearest2',
            'mgr_earlier', 'mgr_later', 'hint_match', 'hint_conflict',
            'null_top_exec', 'null_top_head', 'null_top_other', 'null_inner']


def parse_start(s):
    s = (s or '').strip()
    m = re.fullmatch(r'(\d{4})-(\d{2})-\d{2}', s)
    if m: return (int(m[1]), int(m[2]))
    m = re.fullmatch(r'([A-Za-z]{3}) (\d{4})', s)
    if m: return (int(m[2]), MON.get(m[1].lower()))
    m = re.fullmatch(r'(\d{2})/(\d{4})', s)
    if m: return (int(m[2]), int(m[1]))
    if re.fullmatch(r'\d{4}', s): return (int(s), None)
    return None


def name_key(n):
    n = (n or '').strip().lower()
    if not n: return None
    if ',' in n:
        last, first = [x.strip() for x in n.split(',', 1)]
    else:
        w = n.split(); first, last = ' '.join(w[:-1]), (w[-1] if w else '')
    return (last, first[0]) if first and last else None


def earlier(a, b):
    if not a or not b: return None
    if a[0] != b[0]: return a[0] < b[0]
    if a[1] is None or b[1] is None or a[1] == b[1]: return None
    return a[1] < b[1]


def build(root, out):
    rd = lambda p: list(csv.DictReader(open(p, encoding='utf-8')))
    emp = rd(f'{root}/bronze/employees.csv'); edges = {r['person_id']: r for r in rd(f'{root}/truth/edges.csv')}
    tp = TitleParser(); P = {}
    for e in emp:
        r = tp.parse(e['job_title'], e['department'])
        P[e['person_id']] = dict(co=e['company_id'], fn=r.function, rk=r.rank, ex=r.exec_code,
                                 start=parse_start(e['start_date']), nk=name_key(e['full_name']), hint=name_key(e['manager_name_hint']))
    by_co = defaultdict(list)
    for pid, p in P.items(): by_co[p['co']].append(pid)
    rows, group, labels, meta, gid = [], [], [], [], 0
    for co, pids in by_co.items():
        ceos = [m for m in pids if P[m]['rk'] == 0]
        execs = [m for m in pids if P[m]['rk'] == 1 and P[m]['ex']]
        by_fn = defaultdict(list)
        for m in pids:
            if P[m]['rk'] is not None and P[m]['fn'] is not None and P[m]['rk'] >= 2: by_fn[P[m]['fn']].append(m)
        for pid in pids:
            s = P[pid]
            if s['fn'] is None or s['rk'] is None or s['rk'] == 0: continue
            cands = [(m, 'ceo') for m in ceos if m != pid and P[m]['rk'] < s['rk']]
            cands += [(m, 'exec') for m in execs if m != pid and P[m]['rk'] < s['rk'] and s['fn'] in OWNS.get(P[m]['ex'], ())]
            same = [m for m in by_fn.get(s['fn'], []) if m != pid and 0 < s['rk'] - P[m]['rk'] <= 4]
            cands += [(m, 'fn') for m in same]
            if not cands: continue
            ranks = sorted({P[m]['rk'] for m in same}, reverse=True)
            sb = 'exec' if s['rk'] == 1 else 'head' if s['rk'] in (2, 3) else 'other'
            has_fn = len(same) > 0; has_exec = any(t == 'exec' for _, t in cands)
            ed = edges[pid]; truth = ed['true_manager_id']; lab = None
            for i, (m, t) in enumerate(cands):
                if m == truth: lab = i
            if ed['edge_status'] == 'manager_not_in_data': lab = len(cands)
            elif ed['edge_status'] != 'resolved': continue
            gid += 1
            for i, (m, t) in enumerate(cands):
                q = P[m]; f = dict.fromkeys(FEATURES, 0)
                if t == 'ceo':
                    f['ceo_inner' if has_fn else 'ceo_top_' + sb] = 1; f['ceo_exec_avail'] = int(has_exec)
                elif t == 'exec':
                    f['exec_inner' if has_fn else 'exec_top_' + sb] = 1
                else:
                    f['r%d' % q['rk']] = 1; f['gap%d' % (s['rk'] - q['rk'])] = 1
                    f['nearest'] = int(q['rk'] == ranks[0]); f['nearest2'] = int(len(ranks) > 1 and q['rk'] == ranks[1])
                e_ = earlier(q['start'], s['start'])
                if e_ is True: f['mgr_earlier'] = 1
                elif e_ is False: f['mgr_later'] = 1
                if s['hint']:
                    if q['nk'] == s['hint']: f['hint_match'] = 1
                    else: f['hint_conflict'] = 1
                rows.append([f[k] for k in FEATURES]); group.append(gid); labels.append(int(i == lab)); meta.append((pid, m, t, co))
            f = dict.fromkeys(FEATURES, 0); f['null_top_' + sb if not has_fn else 'null_inner'] = 1
            rows.append([f[k] for k in FEATURES]); group.append(gid); labels.append(int(lab == len(cands))); meta.append((pid, None, 'null', co))
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    pickle.dump((np.array(rows, dtype=np.float32), np.array(group, dtype=np.int32), np.array(labels, dtype=np.int8), meta, FEATURES), open(out, 'wb'))
    print(f'{root}: {len(rows)} rows (incl. one "nobody" row per person), {gid} people with candidates')


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else 'data/full', sys.argv[2] if len(sys.argv) > 2 else 'work/features_full.pkl')
