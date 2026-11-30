"""Generate the synthetic dataset: messy 'bronze' tables + hidden 'truth' tables.

    python -m orgchart.generator.build --n-companies 520 --seed 42 --out data/full

Outputs (CSV):
    <out>/bronze/companies.csv   what the pipeline is allowed to see
    <out>/bronze/employees.csv   flat, messy list of people (no manager info except rare hints)
    <out>/truth/edges.csv        true manager of every person + whether it is resolvable
    <out>/truth/people.csv       true function / rank / clean title
    <out>/truth/companies.csv    archetype, noise level and other hidden company facts
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

from . import config as C
from . import names, titles
from .tree import Node, build_company_tree, sample_archetype


def _weighted(rng, mapping):
    keys, weights = zip(*mapping.items())
    return rng.choices(keys, weights=weights)[0]


def _company_name(rng, industry, used):
    for _ in range(50):
        name = f"{rng.choice(names.CO_PREFIX)} {rng.choice(names.CO_SUFFIX[industry])}"
        if name not in used:
            used.add(name)
            return name
    name = f"{rng.choice(names.CO_PREFIX)} {rng.choice(names.CO_SUFFIX[industry])} {len(used)}"
    used.add(name)
    return name


def _sample_size(rng):
    for _ in range(30):
        size = int(rng.lognormvariate(math.log(210), 0.65))
        if C.MIN_EMPLOYEES <= size <= 1800:
            return size
    return rng.randint(C.MIN_EMPLOYEES, 140)


def _size_band(n):
    return "100-199" if n < 200 else "200-499" if n < 500 else "500-999" if n < 1000 else "1000+"


def _random_start(rng, parent_start, founded):
    """Start date; usually after the manager's (a weak but real signal), but not always."""
    lo = parent_start if (parent_start and rng.random() < 0.85) else founded
    span = max((C.AS_OF - lo).days, 30)
    return lo + timedelta(days=int(span * rng.random() ** 0.8))


def generate_company(rng, company_idx, used_names, used_pids):
    industry = _weighted(rng, {k: v[0] for k, v in C.INDUSTRIES.items()})
    size_target = _sample_size(rng)
    archetype = sample_archetype(rng, size_target)
    noise_level = _weighted(rng, C.NOISE_WEIGHTS)
    base_noise = C.NOISE_LEVELS[noise_level] * rng.uniform(0.8, 1.2)

    hq_region = _weighted(rng, C.HQ_REGION_WEIGHTS)
    other = [r for r in C.CITIES if r != hq_region]
    n_extra = 0 if size_target < 200 else rng.choice([0, 1, 1, 2])
    regions = [hq_region] + rng.sample(other, min(n_extra, len(other)))
    if archetype == "regional" and len(regions) < 2:
        regions = [hq_region, rng.choice(other)]

    cid = f"c{company_idx:04d}"
    name = _company_name(rng, industry, used_names)
    domain = "".join(ch for ch in name.lower() if ch.isalnum()) + rng.choice([".com", ".com", ".io", ".com.au", ".co"])

    nodes = build_company_tree(rng, size_target, industry, archetype, regions)

    # --- dropout: some people are simply missing from the data (e.g. incomplete source) ---
    dropped = set()
    drop_rate = rng.choice([0.0, 0.0, 0.005, 0.01, 0.02])
    candidates = [n for n in nodes if n.kind != "ceo" and n.n_reports > 0]
    n_drop = min(int(len(nodes) * drop_rate), len(candidates), max(len(nodes) - C.MIN_EMPLOYEES, 0))
    for n in rng.sample(candidates, n_drop):
        dropped.add(n.idx)

    # --- people attributes ---
    founded = date(rng.randint(1995, 2021), rng.randint(1, 12), 1)
    used_full = set()
    for n in nodes:  # nodes are created parents-first
        parent_start = n.manager.attrs["start"] if n.manager else None
        n.attrs["start"] = _random_start(rng, parent_start, founded) if n.kind != "ceo" else founded
        first, last = rng.choice(names.FIRST_NAMES), rng.choice(names.LAST_NAMES)
        while (first, last) in used_full:
            first, last = rng.choice(names.FIRST_NAMES), rng.choice(names.LAST_NAMES)
        used_full.add((first, last))
        n.attrs["first"], n.attrs["last"] = first, last
        r = n.region or hq_region
        if rng.random() < 0.55 and n.region is None:
            r = hq_region
        city, country = rng.choice(C.CITIES[r])
        n.attrs["city"], n.attrs["country"] = city, country

    kept = [n for n in nodes if n.idx not in dropped]
    pid_of = {}
    for n in kept:
        while True:
            pid = f"p{rng.randrange(10**7):07d}"
            if pid not in used_pids:
                used_pids.add(pid)
                break
        pid_of[n.idx] = pid

    employees, truth_people, truth_edges = [], [], []
    n_unresolvable = 0
    for n in kept:
        source = _weighted(rng, {k: v[0] for k, v in C.SOURCE_SYSTEMS.items()})
        n_eff = min(base_noise * C.SOURCE_SYSTEMS[source][1], 0.85)

        clean = titles.clean_title(rng, n)
        raw_title, fn_kept = titles.noisy_title(rng, n, clean, n_eff)
        dept, dept_status = titles.noisy_department(rng, n, n_eff)
        loc = titles.noisy_location(rng, n.attrs["city"], n.attrs["country"], n_eff)
        start = titles.noisy_date(rng, n.attrs["start"], n_eff)
        full_name = titles.noisy_name(rng, n.attrs["first"], n.attrs["last"], n_eff)
        email = ""
        if rng.random() > 0.20 + 0.3 * n_eff:
            f, l = n.attrs["first"].lower(), n.attrs["last"].lower().replace("'", "")
            email = rng.choice([f"{f}.{l}", f"{f[0]}{l}", f"{f}.{l}"]) + "@" + domain

        # rare, partially wrong manager hint (HRIS exports sometimes carry it)
        hint = ""
        if source == "hris_export" and n.manager is not None and n.manager.idx not in dropped and rng.random() < 0.10:
            if rng.random() < 0.88:
                hint = f"{n.manager.attrs['first']} {n.manager.attrs['last']}"
            else:
                wrong = rng.choice([x for x in nodes if x.rank < n.rank and x.idx not in dropped and x is not n.manager] or [n.manager])
                hint = f"{wrong.attrs['first']} {wrong.attrs['last']}"

        # --- resolvability: can ANY method reasonably know this person's manager? ---
        if n.kind == "ceo":
            status, resolvable, reason = "root", True, ""
            true_mgr = ""
        elif n.manager.idx in dropped:
            status, resolvable, reason = "manager_not_in_data", False, "manager_not_in_data"
            true_mgr = ""
        else:
            status, true_mgr = "resolved", pid_of[n.manager.idx]
            function_signal = fn_kept or (dept_status == "ok")
            if n.kind in ("exec", "ceo"):
                function_signal = True
            resolvable = function_signal
            reason = "" if function_signal else "no_function_signal"
        if not resolvable:
            n_unresolvable += 1

        pid = pid_of[n.idx]
        employees.append({
            "person_id": pid, "company_id": cid, "full_name": full_name, "job_title": raw_title,
            "department": dept, "location": loc, "start_date": start, "email": email,
            "source_system": source, "manager_name_hint": hint,
        })
        truth_people.append({
            "person_id": pid, "company_id": cid, "true_function": n.function, "true_rank": n.rank,
            "true_kind": n.kind, "clean_title": clean, "team": n.team or "", "region": n.region or "",
        })
        truth_edges.append({
            "person_id": pid, "company_id": cid, "true_manager_id": true_mgr, "edge_status": status,
            "resolvable": int(resolvable), "unresolvable_reason": reason,
            "dotted_manager_id": pid_of.get(n.dotted_manager.idx, "") if n.dotted_manager else "",
        })

    rng.shuffle(employees)  # row order must not leak the hierarchy
    company = {"company_id": cid, "company_name": name, "domain": domain, "industry": industry,
               "hq_country": rng.choice(C.CITIES[hq_region])[1], "employee_count_band": _size_band(len(kept))}
    meta = {"company_id": cid, "archetype": archetype, "noise_level": noise_level,
            "n_employees": len(kept), "n_dropped": len(dropped), "n_unresolvable": n_unresolvable,
            "n_regions": len(regions)}
    return company, employees, truth_people, truth_edges, meta


def _write(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def generate(n_companies: int, seed: int, out: Path) -> dict:
    rng = random.Random(seed)
    companies, employees, t_people, t_edges, metas = [], [], [], [], []
    used_names, used_pids = set(), set()
    for i in range(1, n_companies + 1):
        c, e, tp, te, m = generate_company(rng, i, used_names, used_pids)
        companies.append(c); employees += e; t_people += tp; t_edges += te; metas.append(m)
    _write(out / "bronze" / "companies.csv", companies)
    _write(out / "bronze" / "employees.csv", employees)
    _write(out / "truth" / "people.csv", t_people)
    _write(out / "truth" / "edges.csv", t_edges)
    _write(out / "truth" / "companies.csv", metas)
    return {"companies": len(companies), "employees": len(employees)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-companies", type=int, default=520)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path("data/full"))
    a = ap.parse_args()
    print(generate(a.n_companies, a.seed, a.out))


if __name__ == "__main__":
    main()
