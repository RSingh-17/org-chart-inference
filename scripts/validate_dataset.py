"""Validate the generated dataset and print summary statistics.

    python scripts/validate_dataset.py data/full

Exits non-zero if any structural invariant is violated.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def validate(root: Path, min_companies: int = 500) -> dict:
    emp = read(root / "bronze" / "employees.csv")
    comp = read(root / "bronze" / "companies.csv")
    edges = read(root / "truth" / "edges.csv")
    people = {r["person_id"]: r for r in read(root / "truth" / "people.csv")}
    meta = {r["company_id"]: r for r in read(root / "truth" / "companies.csv")}
    errors = []

    # --- bronze must not leak the truth ---
    forbidden = {"true_manager_id", "true_rank", "true_function", "clean_title", "archetype", "resolvable"}
    leaked = forbidden & set(emp[0].keys())
    if leaked:
        errors.append(f"bronze employees leak truth columns: {leaked}")

    # --- size requirements ---
    per_company = Counter(r["company_id"] for r in emp)
    if len(comp) < min_companies:
        errors.append(f"only {len(comp)} companies (need >= {min_companies})")
    small = [c for c, n in per_company.items() if n < 100]
    if small:
        errors.append(f"{len(small)} companies have < 100 employees")

    # --- unique ids ---
    if len({r["person_id"] for r in emp}) != len(emp):
        errors.append("duplicate person_id in employees")

    # --- tree invariants on the truth ---
    by_company = defaultdict(list)
    for e in edges:
        by_company[e["company_id"]].append(e)
    depth_max, span_max, spans = 0, 0, []
    for cid, es in by_company.items():
        pid_set = {e["person_id"] for e in es}
        roots = [e for e in es if e["edge_status"] == "root"]
        if len(roots) != 1:
            errors.append(f"{cid}: {len(roots)} roots")
        parent = {e["person_id"]: e["true_manager_id"] for e in es}
        children = Counter(p for p in parent.values() if p)
        spans += list(children.values())
        span_max = max(span_max, max(children.values(), default=0))
        for e in es:
            m = e["true_manager_id"]
            if m:
                if m not in pid_set:
                    errors.append(f"{cid}: manager {m} not in company")
                elif int(people[m]["true_rank"]) >= int(people[e["person_id"]]["true_rank"]):
                    errors.append(f"{cid}: manager {m} not more senior than {e['person_id']}")
        # cycle / depth check
        for pid in pid_set:
            seen, cur, d = set(), pid, 0
            while parent.get(cur):
                if cur in seen:
                    errors.append(f"{cid}: cycle at {pid}")
                    break
                seen.add(cur)
                cur = parent[cur]
                d += 1
            depth_max = max(depth_max, d)

    # --- messiness statistics ---
    n = len(emp)
    stats = {
        "companies": len(comp), "employees": n,
        "employees_per_company": {"min": min(per_company.values()), "median": sorted(per_company.values())[len(per_company) // 2],
                                  "max": max(per_company.values())},
        "industries": dict(Counter(c["industry"] for c in comp)),
        "archetypes": dict(Counter(m["archetype"] for m in meta.values())),
        "noise_levels": dict(Counter(m["noise_level"] for m in meta.values())),
        "size_bands": dict(Counter(c["employee_count_band"] for c in comp)),
        "missing_title_pct": round(100 * sum(1 for r in emp if r["job_title"].strip() in ("", "N/A", "TBD", "-", "Unknown", "n.a.")) / n, 1),
        "missing_department_pct": round(100 * sum(1 for r in emp if not r["department"]) / n, 1),
        "missing_location_pct": round(100 * sum(1 for r in emp if not r["location"]) / n, 1),
        "missing_start_date_pct": round(100 * sum(1 for r in emp if not r["start_date"]) / n, 1),
        "missing_email_pct": round(100 * sum(1 for r in emp if not r["email"]) / n, 1),
        "manager_hint_pct": round(100 * sum(1 for r in emp if r["manager_name_hint"]) / n, 1),
        "distinct_raw_titles": len({r["job_title"] for r in emp}),
        "distinct_clean_titles": len({p["clean_title"] for p in people.values()}),
        "edge_status": dict(Counter(e["edge_status"] for e in edges)),
        "unresolvable_reasons": dict(Counter(e["unresolvable_reason"] or "none" for e in edges)),
        "unresolvable_pct": round(100 * sum(1 for e in edges if e["resolvable"] == "0") / len(edges), 2),
        "avg_span_of_control": round(sum(spans) / len(spans), 2), "max_span": span_max, "max_depth": depth_max,
        "rank_distribution": dict(sorted(Counter(p["true_rank"] for p in people.values()).items())),
        "dotted_line_edges": sum(1 for e in edges if e["dotted_manager_id"]),
    }
    return {"errors": errors, "stats": stats}


if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "data/full")
    min_c = int(sys.argv[2]) if len(sys.argv) > 2 else 500   # e.g. pass 1 for the small sample
    res = validate(root, min_companies=min_c)
    print(json.dumps(res["stats"], indent=2))
    if res["errors"]:
        print(f"\n{len(res['errors'])} ERRORS:")
        for e in res["errors"][:20]:
            print(" -", e)
        sys.exit(1)
    print("\nOK: all structural invariants hold.")
