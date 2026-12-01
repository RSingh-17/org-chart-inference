"""Turn the CSV exported from Snowflake (dbt/analyses/export_for_app.sql) into the files the website loads.

    python3 scripts/export_app_data.py raw/edges.csv app/data

Writes (standard library only):
    app/data/index.json              list of companies for the picker
    app/data/metrics.json            accuracy numbers computed from the export (precision vs confidence, calibration, ...)
    app/data/companies/<id>.json     one file per company, loaded on demand when it is picked

The export contains the hidden truth, so the website can show an "overlay the truth" view that grades the work.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

DEFAULT_TAU = 0.9709598853868195          # chosen on validation companies; see docs/mapping-notes.md and the write-up
THRESHOLDS = [0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99]
DECISION_CODE = {
    "edge": "edge",
    "top of company": "top",
    "blank: title not understood": "title",
    "blank: no candidate managers": "nocand",
    "blank: not confident enough": "low",
}
RANK_NAMES = {1: "C-level", 2: "VP / Head", 3: "Director", 4: "Manager", 5: "Lead / Senior IC", 6: "IC", 7: "Junior"}


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [{k.strip().lower(): (v or "").strip() for k, v in r.items()} for r in rows]   # Snowflake exports UPPERCASE headers


def to_float(x: str):
    return float(x) if x != "" else None


def is_heldout(company_id: str) -> bool:
    """Companies whose number ends in 6-9: the scoring weights were NOT fitted on these."""
    return int(company_id.lstrip("c") or 0) % 10 >= 6


def curve(rows: list[dict], thresholds=THRESHOLDS) -> list[dict]:
    true_edges = sum(1 for r in rows if r["edge_status"] == "resolved")
    people = sum(1 for r in rows if r["edge_status"] != "root")
    out = []
    for t in thresholds:
        given = correct = 0
        for r in rows:
            p = to_float(r["best_candidate_confidence"])
            if r["best_candidate_id"] and p is not None and p >= t:
                given += 1
                correct += int(r["best_candidate_id"] == r["true_manager_id"])
        out.append({
            "threshold": t, "edges_given": given, "correct": correct, "wrong": given - correct,
            "precision": round(correct / given, 4) if given else None,
            "coverage": round(correct / true_edges, 4) if true_edges else None,
            "wrong_per_1000_people": round(1000 * (given - correct) / people, 2) if people else None,
        })
    return out


def calibration(rows: list[dict]) -> list[dict]:
    bins = [(0, .3), (.3, .5), (.5, .7), (.7, .8), (.8, .9), (.9, .95), (.95, 1.0001)]
    out = []
    for a, b in bins:
        sel = [r for r in rows if r["best_candidate_id"] and to_float(r["best_candidate_confidence"]) is not None
               and a <= to_float(r["best_candidate_confidence"]) < b]
        if sel:
            right = sum(r["best_candidate_id"] == r["true_manager_id"] for r in sel)
            out.append({"from": a, "to": min(b, 1.0), "n": len(sel), "right": round(right / len(sel), 4)})
    return out


def by_seniority(rows: list[dict], tau: float) -> list[dict]:
    out = []
    for rank in range(1, 8):
        grp = [r for r in rows if r["rank_level"] == str(rank)]
        true_edges = sum(1 for r in grp if r["edge_status"] == "resolved")
        given = [r for r in grp if r["best_candidate_id"] and (to_float(r["best_candidate_confidence"]) or 0) >= tau]
        correct = sum(r["best_candidate_id"] == r["true_manager_id"] for r in given)
        out.append({"rank": rank, "name": RANK_NAMES[rank], "true_edges": true_edges, "edges_given": len(given),
                    "correct": correct, "precision": round(correct / len(given), 4) if given else None,
                    "found": round(correct / true_edges, 4) if true_edges else None})
    return out


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "raw/edges.csv")
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "app/data")
    tau = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_TAU
    rows = read_rows(src)
    if not rows:
        sys.exit("no rows found in " + str(src))
    need = {"person_id", "company_id", "company_name", "industry", "full_name", "job_title", "function_name", "rank_level",
            "best_candidate_id", "best_candidate_confidence", "decision", "true_manager_id", "edge_status"}
    missing = need - set(rows[0])
    if missing:
        sys.exit(f"the CSV is missing columns: {sorted(missing)}")

    (out / "companies").mkdir(parents=True, exist_ok=True)
    by_company = defaultdict(list)
    for r in rows:
        by_company[r["company_id"]].append(r)

    index = []
    for cid, rs in sorted(by_company.items()):
        people = []
        for r in rs:
            people.append({
                "id": r["person_id"], "n": r["full_name"], "t": r["job_title"], "f": r["function_name"] or None,
                "r": int(r["rank_level"]) if r["rank_level"] != "" else None,
                "bc": r["best_candidate_id"] or None,
                "bp": to_float(r["best_candidate_confidence"]),
                "d": DECISION_CODE.get(r["decision"], "low"),
                "tm": r["true_manager_id"] or None, "ts": r["edge_status"],
            })
        people.sort(key=lambda p: (p["r"] if p["r"] is not None else 99, p["n"]))
        edges_default = sum(1 for p in people if p["bc"] and p["bp"] is not None and p["bp"] >= tau)
        (out / "companies" / f"{cid}.json").write_text(
            json.dumps({"id": cid, "name": rs[0]["company_name"], "industry": rs[0]["industry"], "people": people},
                       separators=(",", ":")), encoding="utf-8")
        index.append({"id": cid, "name": rs[0]["company_name"], "industry": rs[0]["industry"],
                      "people": len(people), "edges": edges_default, "heldout": is_heldout(cid)})

    heldout = [r for r in rows if is_heldout(r["company_id"])]
    decisions = defaultdict(int)
    for r in rows:
        decisions[DECISION_CODE.get(r["decision"], "low")] += 1
    metrics = {
        "default_tau": tau,
        "companies": len(index), "people": len(rows),
        "decision_counts": dict(decisions),
        "heldout": {"companies": sum(1 for c in index if c["heldout"]), "people": len(heldout),
                    "curve": curve(heldout), "calibration": calibration(heldout), "by_seniority": by_seniority(heldout, tau)},
        "all": {"curve": curve(rows), "calibration": calibration(rows), "by_seniority": by_seniority(rows, tau)},
    }
    (out / "index.json").write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    total = sum(f.stat().st_size for f in (out / "companies").glob("*.json"))
    print(f"wrote {len(index)} company files ({total / 1e6:.1f} MB), index.json and metrics.json to {out}")


if __name__ == "__main__":
    main()
