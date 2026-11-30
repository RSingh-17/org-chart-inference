# Mapping notes: job title -> function and rank

Running notes on the silver layer's title parsing. For each rule: what it does, why it exists, what it
gets wrong. Written so it can be explained out loud in an interview.

## 1. The core idea

Turn free-text job titles into two structured fields the manager-matching step can use:

- **function** (Engineering, Sales, Security, ...) and
- **rank** (0 = CEO ... 7 = junior), each with a **confidence/evidence label**.

Principle: **if the evidence is missing or contradictory, return NULL. Never guess.** A NULL title field
is fine downstream, because a wrong edge is worse than no edge.

## 2. The rules live in data, not code

Eight small CSV files in `dbt/seeds/` hold every rule. dbt loads them as tables, and the Python
reference parser (`src/orgchart/silver/title_parser.py`) reads the exact same files. Why:

- A reviewer can read and challenge a rule in a spreadsheet, with no code reading.
- A new abbreviation is a one-line change, and it is version-controlled in git.
- Python (for fast measurement) and SQL (for the warehouse) cannot drift apart, since both read the same rules.

| File | What it holds |
|---|---|
| `title_abbreviations.csv` | `sr`->senior, `mgr`->manager, `dir`->director, `vp`->vice president, ... |
| `function_keywords.csv` | phrase -> function (`customer success`, `devops`, `fpa`, ...); `weak=1` rows only count as a last resort (`engineer`, `product`) |
| `rank_keywords.csv` | phrase -> rank, with a confidence per phrase and a note on why |
| `ic_role_phrases.csv` | role names that contain "manager" but are individual contributors (`product manager`) |
| `exec_titles.csv` | CTO, CFO, ... -> `exec_code` (which function cluster a C-level owns) |
| `vague_titles.csv` | titles with no usable information alone (`consultant`, `analyst`, `manager`) |
| `missing_title_values.csv` | placeholders treated as missing (`n/a`, `tbd`, `-`) |
| `department_map.csv` | department strings the keyword scan can't resolve (`technology`, `creative`) |

## 3. The steps, in order

1. **Missing check.** Blank, `N/A`, `TBD`, `-` -> status `missing`. No guess.
2. **Normalise.** Lowercase; take parentheses out of the main parse (`(Acting)` becomes a flag; `(Product)` on an
   engineer is a dotted-line hint, not their function); protect `r&d` and `fp&a`; turn `, - | /` into separators.
3. **Expand abbreviations** token by token (`Sr.` -> senior).
4. **Repair typos.** For every vocabulary word of 5+ letters, precompute its one-slip variants (one letter dropped,
   doubled, or swapped with its neighbour). A word of 4+ letters that is not already a known word is replaced by the
   vocabulary word it is a variant of, but only if that variant points to **exactly one** word. Known short words and
   abbreviations are never "repaired". (Substitution typos such as `Managar` are not repaired; the generator never
   makes them. This is a deliberate, documented limit.)
5. **Vague check.** If the whole title is a generic word -> status `vague`, function and rank stay NULL.
6. **Executives.** `CTO`, `Chief Financial Officer` -> rank 1, function "Executive", plus the `exec_code`.
7. **Function.** Look at the text before the first comma, then the whole title. The longest non-weak phrase wins, ties
   go to the leftmost word, and weak keywords are a last resort.
8. **Rank.** The most senior matching tier wins (`Senior Director` -> director, not senior). Longer phrases claim their
   words first, so `vice president` can't also count as `president`. With no rank word, the default is IC (6).
9. **Department as a second opinion.** The department string goes through the same function scan. Result labels:
   `agree`, `title_only`, `dept_only`, `title_over_dept` (they conflict; the title wins), `exec_title`, `none`.

The label is a feature for the later scoring step: `agree` is much more trustworthy than `dept_only`.

## 4. Decisions and judgement calls (and why)

- **Longest phrase wins** (`product marketing` -> Marketing, not Product; `it support` -> IT, not Support). Simple to explain, and it fixed several confusions.
- **Title beats department when they conflict.** Departments go stale; titles rarely do. Measured: when they disagree, the title is right 99.6% of the time.
- **Typos are repaired, not ignored**, but only when the fix is unique. A wrong "repair" is worse than a miss.
- **Parentheses are ignored for function.** `Engineer (Product)` is a dotted-line hint, and must not make someone a Product person.
- **`ciso`, `chief data officer`, `cio`, `chief legal officer` = rank 2 (VP level), confidence medium.** In many real companies these are C-level. Here they report to the CTO/COO, so I set them to VP level. This is a judgement call, marked in the seed file.
- **`manager` inside `Customer Success Manager` / `Product Manager` / `Account Manager` is a role, not a rank.** Rank 6, but with confidence **low**, because at some companies it is really a manager title (see 5).
- **`head` without "of"** (`Head - Sales`) counts as rank 2. Found by error analysis.
- **`eng` expands to `engineering`** (not `engineer`), so `Network Eng.` needed an explicit `network engineering` -> IT phrase.

## 5. Known limits (say these out loud in the interview)

1. **Same title, different rank.** `Customer Success Manager` is a team member in one company and a team manager in another. No title rule can tell. 325 of 146,283 people (0.2%) fall here. The parser says rank 6 with **low** confidence; the later steps must use other signals (team size, start date, who sits above).
2. **Title missing or vague and the department lies.** If the title gives nothing, the department alone decides, and it is wrong ~3.4% of the time. Such rows are labelled `dept_only`, so the scorer can trust them less.
3. **Ambiguous legal/finance titles** (`General Counsel`, `Controller`) are low confidence on rank.
4. **Rank is only as good as the title.** `Manager` alone says nothing about level.
5. **Synthetic-vocabulary caveat.** I wrote both the data generator and these rules, so the vocabulary overlaps. Real data will contain titles this table has never seen, and coverage there will be lower. The answer to that is the planned LLM fallback for unparsed titles (cached) and measuring coverage on real-looking data, not trusting these numbers as a prediction for real life.

## 6. Measured results (against the hidden truth; the parser never saw `truth/`)

Dataset seed 42 (520 companies, 146,283 people), after three rounds of error-analysis fixes:

| Slice | Function coverage / accuracy | Rank coverage / exact |
|---|---|---|
| All people | 96.9% / 99.7% | 88.9% / 99.7% |
| Low-noise companies | 99.1% / 99.9% | 93.2% / 99.8% |
| Medium noise | 97.4% / 99.7% | 89.1% / 99.7% |
| High noise | 93.5% / 99.4% | 83.3% / 99.7% |
| Title present (`ok`) | 100.0% / 100.0% | 100.0% / 99.7% |
| Title vague | 73.0% / 96.6% | 0% (by design) |
| Title missing | 71.5% / 96.6% | 0% (by design) |

- Confidently wrong functions (`agree`, `title_only`, `exec_title`): **6 of 126,723**.
- Holdout check: a fresh dataset (seed 99, 52,897 people) that the rules were never tuned on gave function accuracy 99.6% and rank accuracy 99.8%, with 1 confidently wrong function in 45,698.
- Coverage is lower than accuracy on purpose: rank is NULL for vague/missing titles (11% of people) rather than guessed.

## 6b. Error-analysis log (what I changed and why)

| Round | Found | Fix | Effect |
|---|---|---|---|
| 0 | `VP of Sales` came out as CEO-level | Longer rank phrases claim their words first | removed a whole class of false rank 0 |
| 1 | `Network Eng.` read as Engineering (279 people) | added `network engineering` -> IT | IT -> Engineering confusions gone |
| 1 | `Head - Sales` read as IC | added bare `head` -> rank 2 | 41 rank errors gone |
| 1 | `Customer Success Manager` silently rank 6 | now rank 6 with **low** confidence | honest instead of quietly wrong |
| 2 | `Cief Technology Officer`, `Staf ...` not repaired | typo repair extended to 4-letter words, with a safe list | ~40 rank errors gone |

## 7. SQL port (dbt on Snowflake)

Models in `dbt/models/silver/`, one small step each so a failure is easy to locate:

| Model | What it does | Python equivalent |
|---|---|---|
| `title_text_inputs` | distinct titles and departments (about 61k pairs instead of 146k rows) | n/a |
| `title_text_normalised` | lowercase, parentheses and flags, separators | `normalise` |
| `title_typo_vocab`, `title_typo_variants` | vocabulary and one-slip variants | `_typo_variants` |
| `title_text_tokens` | words, abbreviation expansion, typo repair, segment number | `normalise` + `_repair` |
| `title_text_function` | longest non-weak phrase wins; primary segment first | `_function` |
| `title_text_rank` | seniority tier, C-level detection, IC-role handling | `_rank` |
| `silver_title_parsed` | decision order: missing, vague, C-level, CEO, title, department | `parse` |
| `silver_employees_parsed` | every employee with the parsed fields | n/a |

**Design change made for the port:** the first Python version repaired typos with an edit-distance search. Snowflake's
`EDITDISTANCE` counts a swapped pair as 2, so the SQL uses precomputed variants instead. I switched the Python parser to
the same method so the two agree exactly. On 61,554 distinct (title, department) pairs this changed only 6 results, all
for the better (`Accouns Payable` used to be left unrepaired because two words were within one edit).

**Parity targets (Python reference, 146,283 people):**

| Metric | Expected counts |
|---|---|
| `function_source` | agree 96,790 / title_only 27,762 / dept_only 12,045 / title_over_dept 3,005 / exec_title 2,178 / none 4,503 |
| `title_status` | ok 130,001 / vague 12,526 / missing 3,756 |
| `rank_level` | 0: 507 / 1: 1,671 / 2: 1,218 / 3: 7,886 / 4: 11,845 / 5: 21,550 / 6: 60,129 / 7: 25,195 / NULL: 16,282 |
| `rank_confidence` | high 51,404 / medium 73,999 / low 4,598 / none 16,282 |

Any difference between the SQL and these numbers is a bug in one of the two, and will be logged here.
