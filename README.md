# Org Chart Inference

Infer who reports to whom from a flat list of people and job titles, with a **confidence on every
reporting line** and **no guess when the evidence is weak** (a wrong edge is worse than no edge).

> Status: **Day 1 done** (synthetic data generator with hidden ground truth). **Day 2 in progress**:
> rule-based title normalisation (mapping tables + measured accuracy). dbt/Snowflake models, manager
> inference, the LLM step, the hosted app and the write-up come next.

## Why the data is built this way

The hard part of this task is knowing whether the answer is right, so the generator builds the
**true org tree first**, then derives the messy flat list from it. Every edge therefore has a known answer.

- **Scale:** 520 companies, 100 to ~1,350 employees each (median ~230), ~145k people, 10 industries.
- **Structure variety (hidden archetype per company):** hierarchical, flat startup, matrix (dotted-line
  managers) and regional (region heads under Sales / Support / Operations).
- **Mess (hidden noise level per company, plus per-source multiplier):** abbreviations (`Sr.`, `Dir.`,
  `Mgr`), typos, odd casing and spacing, `(Acting)` tags, function-specific titles (`CISO`, `Controller`,
  `General Counsel`), vague titles (`Consultant`), placeholders (`N/A`), and missing department,
  location, start date and email.
- **Other signals to extract or derive:** team names, locations, start dates (managers usually start
  earlier), email domains, and a rare, sometimes wrong `manager_name_hint` from HRIS-style exports.
- **Built-in traps for abstention:** some edges are *deliberately unresolvable*
  (`manager_not_in_data`: the manager was dropped from the data; `no_function_signal`: neither title nor
  department reveals the function). The correct answer there is to leave the manager blank.
- **No leakage:** person IDs are random and rows are shuffled, so neither order nor ID reveals the
  hierarchy. Truth lives in a separate `truth/` folder that only the eval step may read.

## Layout

```
src/orgchart/generator/   config.py, tree.py (true tree), titles.py (noise), build.py (CSV writer)
scripts/validate_dataset.py   structural checks + messiness statistics
scripts/eval_title_parser.py  grades the title parser against the hidden truth
dbt/seeds/                the mapping tables (rules as data) shared by dbt and the Python reference parser
src/orgchart/silver/      title_parser.py: reference implementation of the silver layer
docs/mapping-notes.md     every rule, why it exists, what it gets wrong, measured results
tests/                    determinism, invariants, no-leak, size and abstention-flag tests
data/sample/              small committed sample (12 companies); data/full is generated, not committed
```

Tables: `bronze/{companies,employees}.csv` (what the pipeline sees) and
`truth/{edges,people,companies}.csv` (hidden: true manager, true function/rank, archetype, noise level).

## Run

```bash
make generate     # full dataset -> data/full   (about 5 seconds, standard library only)
make validate     # checks every invariant, prints statistics
make test         # unit tests
make eval-titles  # accuracy of the title parser vs truth
make sample       # regenerate data/sample
```

## Planned next

Bronze/silver/gold models in dbt on Snowflake, a cheap-first inference pipeline (rules and scoring,
then an LLM only for ambiguous cases), a threshold chosen from the data, an eval harness (precision,
coverage, calibration, cost), an Airflow DAG, and a hosted app with the org chart and eval dashboard.
