# Org chart inference: approach, decisions and measurements

**Live app:** https://org-chart-inference-ten.vercel.app/  |  **Stack:** Python, Snowflake, dbt, static website on Vercel

## The problem and my stance

Given a flat list of people with job titles, infer who reports to whom, with a confidence on each line.
The brief says *a wrong edge is worse than no edge*. I treated that as the design goal, not a slogan:
the system answers only when it is confident, says why it is silent otherwise, and is graded on wrong answers as much as right ones.

## 1. The data (and how I know if the answer is right)

There is no dataset, so the hard part is knowing the right answer. The generator (`src/orgchart/generator`) builds the **true org tree first**,
then derives the messy flat list from it. Every reporting line therefore has a known answer.

- 520 companies, 146,283 people, 100 to 1,353 per company (median 229), 10 industries.
- Four structures: hierarchical (276 companies), flat startup (94), matrix with dotted lines (94), regional (56).
- Mess: 40,686 distinct raw titles for 12,323 clean ones (abbreviations, typos, casing, `(Acting)`, vague titles like "Consultant"),
  22% of departments, 20% of locations, 10% of start dates and 28% of emails missing, plus a rare, sometimes wrong manager-name hint.
- Traps: 6% of edges are **deliberately unresolvable** (the real manager was dropped from the data, or neither title nor department reveals the function).
  The right answer there is a blank.
- No leakage: random IDs, shuffled rows, and the truth lives in a separate Snowflake schema that the pipeline role cannot read.

## 2. Pipeline (Snowflake + dbt, bronze to silver to gold)

| Layer | What happens | Models |
|---|---|---|
| Bronze | raw tables, untouched | `BRONZE.EMPLOYEES`, `BRONZE.COMPANIES` |
| Mapping | the rules, as data: 10 seed tables (abbreviations, keywords, rank words, exec ownership, scoring weights) | `dbt/seeds/*.csv` |
| Silver | titles to function and rank; candidate managers; features | 11 models |
| Gold | scores, probabilities, final edges with a reason for every blank | `gold_manager_scores`, `gold_org_edges` |

14 table models, 10 seeds and 49 tests build in under a minute. Rules live in seed tables, so they can be read and changed without touching code.

**Method: prototype, measure, port.** I wrote each layer in Python first, so I could measure against the hidden truth and fix quickly, then ported it to
dbt SQL and checked that Snowflake reproduces the Python numbers exactly (every count in the silver checks, and every row of the final accuracy tables).

## 3. Inference in three steps

1. **Understand the title.** Rules turn a messy title into a function and a seniority rank, using the mapping tables, typo repair (one dropped, doubled or swapped letter
   matched to a unique known word) and the department as a second opinion. If the evidence is missing or conflicts, the answer is NULL.
   *Result:* function coverage 96.9% at 99.7% accuracy; rank coverage 88.9% at 99.7%; 6 confidently wrong functions out of 126,730. On a fresh dataset the rules were never tuned on: 99.6% and 99.8%.
2. **List candidate managers.** Same company, more senior, same function within 4 rank levels, plus the CEO and the C-level who owns the function.
   *Result:* the true manager is on the list for 81.9% of edges. The rest are parsing failures (no usable function or rank for the person, or for the manager), which the model should leave blank anyway.
3. **Score and decide.** A conditional-logit model (each person chooses one candidate or "nobody in this list") gives probabilities.
   Weights were fitted offline on a labelled 30% sample of companies and stored as a dbt seed (`research/train_scoring.py` reproduces them exactly).
   A link is shown only if its confidence is at least 97.1%.

**Signals and what I dropped.** Rank structure, whether the person is the top of their function, the HR manager-name hint and start dates earned their place on separate validation companies
(start dates lifted coverage at 98% precision from 5.6% to 10.7%). Team words in titles and location added nothing, so I removed them.

## 4. How I measured, and the mistakes it caught

Companies were split by number: weights fitted on one third, features and the threshold chosen on another, and final claims made only on **freshly generated datasets with new random seeds**.
I needed those because I kept finding things by looking at results, which is a quiet way of fooling yourself.

- The model almost never answered for C-levels (3% of them) even though the CEO was right every time. It needed to know who was asking (C-level, VP or Director, or other). After adding that, C-levels are answered about 96% of the time at 100% precision.
- On the first unseen dataset the precision target of 95% was **missed (94.4%)**, mostly because of Directors. A wrong edge is worse than no edge, so I raised the target to 98% *before* testing on the next dataset.

## 5. Results

On a third unseen dataset (seed 2024, 300 companies, 85,011 people):

| Method | Links shown | Wrong | Precision | Real links found | Wrong per 1,000 people |
|---|---|---|---|---|---|
| Simple rule: nearest rank level | 19,944 | 4,739 | 76.2% | 18.4% | 55.7 |
| Model, 95% target | 14,037 | 506 | 96.4% | 16.3% | 6.0 |
| **Model, 98% target (default)** | **7,552** | **100** | **98.7%** | **9.0%** | **1.2** |

In the app, on the 208 held-out companies of the main dataset: 99.1% right, 9.0% of real links found, 0.8 wrong per 1,000 people. By level: C-level 95.7% found, managers 30.5%,
leads 19.5%, ICs 4.7%, and VPs and Directors about 3% (their confidence is not reliable enough to clear the bar, so they stay blank).

## 6. Honest limits

- **Coverage is low by design.** Titles alone cannot say which of ten same-level managers someone reports to. At 98% precision, about 9% of real links are shown.
  The app has a confidence slider so the trade-off is visible, and an overlay that grades every link against the truth.
- **Confidence is honest only at the top.** Links rated 95 to 100% are right 97.0% of the time and 90 to 95% about 91%, but the 70 to 80% band is right only 62% of the time.
  The default cut-off sits in the trustworthy range. The 90 to 95% band holds many correct Director links that are hidden.
- **Synthetic vocabulary.** I wrote both the generator and the title rules, so their vocabularies overlap and real data would have unseen titles and lower coverage.
  The planned answer is an LLM fallback for titles the rules cannot parse, with caching and the same evaluation. **I did not build it.**
- **Weights need labels.** Fitting needs a labelled sample; in real data that is a hand-labelled set, which is not free.
- **Not built:** an LLM step, an Airflow DAG (`dbt build` is the orchestration for now), and a chat interface (the app has a role-search box instead).
- The 208 "held-out" companies were looked at during early exploration, so the unseen-seed datasets are the cleaner evidence.

## 7. What I would do next

1. A signal for "only one candidate at the nearest rank level", which should rescue many hidden Director links (to be measured on fresh data, not assumed).
2. An LLM fallback for the 11% of people whose titles cannot be parsed, evaluated against the truth with cost tracked per call.
3. Learn the executive-to-function mapping from data (today it is a seed that encodes a business assumption).
4. Schedule the build in Airflow with alerts.

## Reproduce

```bash
make generate && make test                      # dataset (about 5 s) and tests
python3 scripts/validate_dataset.py data/full
# load data/full into Snowflake BRONZE / TRUTH, then:  cd dbt && dbt build
python3 research/scoring_features.py data/full work/features_full.pkl
python3 research/train_scoring.py work/features_full.pkl work/weights.csv       # reproduces dbt/seeds/manager_scoring_weights.csv
# unseen-data check: see the docstring in research/eval_unseen.py
```
