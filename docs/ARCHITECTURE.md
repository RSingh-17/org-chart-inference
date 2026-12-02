# Architecture

High-level design first, then the low-level design: data model, every dbt model and seed, the algorithms, security, testing and deployment.
Diagrams are Mermaid, so GitHub draws them directly.

## 0. Complete end-to-end project flowchart

```mermaid
flowchart TB
  subgraph GEN["🐍 1. Synthetic Data Generator (Python stdlib)"]
    G1["🌲 Tree & Title Builder\n520 companies · ~146k people"] --> G2["⚡ Noise & Traps\ntypos · gaps · dropped managers"]
    G2 --> BRONZE["📥 BRONZE CSVs\nshuffled · no truth"]
    G1 --> TRUTH["🔒 TRUTH CSVs\nhidden answer key"]
    G2 --> TRUTH
  end

  subgraph RES["🔬 2. Offline Research & Training (SciPy)"]
    R1["📊 Split 30% Train / 30% Val / 40% Held-Out\n+ fresh seeds 777 & 2024"] --> R2["⚖️ Fit 27 Weights on 23 Signals\npick 0.971 cut-off"]
    R2 -->|"manager_scoring_weights.csv"| SEEDS
  end

  subgraph DBT["❄️ 3. Snowflake + dbt Core (Pipeline Role — zero access to TRUTH)"]
    SEEDS["📋 MAPPING Schema\n10 rule seeds as data"]
    subgraph S1["🥈 SILVER: Title Parsing"]
      T1["🔤 title_text_inputs (~40k)"] --> T2["🧹 normalised & tokens\n+ 1-slip typo repair"]
      T2 --> T3["🏷️ function & rank\n+ silver_title_parsed"]
      T3 --> T4["👤 silver_employees_parsed"]
    end
    subgraph S2["🥈 SILVER: Candidates & Features"]
      T4 --> C1["🔍 silver_manager_candidates\nsame co · gap <= 4 · CEO/C-level"]
      C1 --> C2["🎯 silver_manager_seekers\n+ 23 candidate features"]
    end
    subgraph GLD["🥇 GOLD: Scoring & Abstention"]
      C2 --> GO1["🧮 gold_manager_scores\nsoftmax + nobody option"]
      GO1 --> GO2{"🎚️ p >= 0.971?"}
      GO2 -- "✅ yes" --> GO3["✅ gold_org_edges\nShow link (98.7% prec)"]
      GO2 -- "🚫 no" --> GO4["🚫 gold_org_edges\nBlank + reason"]
    end
    SEEDS --> T2
    SEEDS --> T3
    SEEDS --> GO1
  end

  subgraph EXP["🛡️ 4. Eval & Static Packaging (Eval Role)"]
    E1["🔐 Snowsight: export_for_app.sql\njoins GOLD + TRUTH → raw/edges.csv"] --> E2["📦 scripts/export_app_data.py\n522 JSONs in app/data/ (~24 MB)"]
  end

  subgraph WEB["🌐 5. Vercel Static Site (app/ & vercel.json)"]
    W1["🚀 org-chart-inference-ten.vercel.app\nPan/zoom tree · Inspector · Truth overlay · Accuracy"]
  end

  BRONZE --> T1
  BRONZE --> T4
  GO3 --> E1
  GO4 --> E1
  TRUTH -.->|"Eval role only"| E1
  E2 --> W1

  classDef blueBox fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a,rx:8,ry:8
  classDef redBox fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#7f1d1d,rx:8,ry:8
  classDef amberBox fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f,rx:8,ry:8
  classDef purpleBox fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95,rx:8,ry:8
  classDef skyBox fill:#e0f2fe,stroke:#0284c7,stroke-width:2px,color:#0c4a6e,rx:8,ry:8
  classDef greenBox fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d,rx:8,ry:8
  classDef slateBox fill:#f1f5f9,stroke:#64748b,stroke-width:2px,color:#1e293b,rx:8,ry:8
  classDef indigoBox fill:#e0e7ff,stroke:#4f46e5,stroke-width:2px,color:#312e81,rx:8,ry:8

  class G1,G2,BRONZE blueBox
  class TRUTH,E1 redBox
  class R1,R2,GO2 amberBox
  class SEEDS purpleBox
  class T1,T2,T3,T4,C1,C2 skyBox
  class GO1,GO3 greenBox
  class GO4,E2 slateBox
  class W1 indigoBox

  style GEN fill:#eff6ff,stroke:#60a5fa,stroke-width:2px,color:#1e40af
  style RES fill:#fffbeb,stroke:#fbbf24,stroke-width:2px,color:#92400e
  style DBT fill:#f0fdf4,stroke:#4ade80,stroke-width:2px,color:#166534
  style S1 fill:#f0f9ff,stroke:#38bdf8,stroke-width:1.5px,color:#0369a1
  style S2 fill:#f0f9ff,stroke:#38bdf8,stroke-width:1.5px,color:#0369a1
  style GLD fill:#ecfdf5,stroke:#34d399,stroke-width:1.5px,color:#047857
  style EXP fill:#fef2f2,stroke:#f87171,stroke-width:2px,color:#991b1b
  style WEB fill:#eef2ff,stroke:#818cf8,stroke-width:2px,color:#3730a3
```

## 1. High-level design

```mermaid
flowchart LR
  G["Generator<br/>Python, seeded"] --> W["Snowflake + dbt<br/>bronze to gold"]
  W --> E["Export script<br/>CSV to JSON"]
  E --> S["Static website<br/>on Vercel"]
  R["Research scripts<br/>fit weights offline"] -.->|"weights as a dbt seed"| W
```

| Part | Technology | Responsibility | Where |
|---|---|---|---|
| Generator | Python (standard library) | Builds the true org tree first, then the messy rows; writes bronze files and hidden truth files | `src/orgchart/generator/` |
| Warehouse | Snowflake | Stores raw (bronze), rules (mapping), structured (silver), answers (gold) and the hidden truth | schemas `BRONZE`, `MAPPING`, `SILVER`, `GOLD`, `TRUTH` |
| Transformations | dbt Core | 14 table models, 10 seeds, 49 tests; rules live in seeds | `dbt/` |
| Research | Python, NumPy, SciPy | Builds features, fits the scoring weights, grades on unseen data | `research/` |
| Export | Python | Turns the Snowflake export into one JSON file per company plus metrics | `scripts/export_app_data.py` |
| Website | HTML, CSS, JavaScript | Org chart, confidence slider, truth overlay, role search, accuracy page; reads static JSON only | `app/` |

## 2. Generator design

```mermaid
flowchart LR
  T["Tree builder<br/>true org chart"] --> TW["Title writer<br/>clean titles"]
  TW --> N["Noise<br/>typos, gaps, traps"]
  N --> B["Bronze files<br/>pipeline input"]
  T --> TR["Truth files<br/>true manager, rank, function"]
  TW --> TR
```

- Company structure varies: hierarchical, flat startup, matrix (dotted lines), regional.
- Noise varies per company and per source system: abbreviations, typos, casing, `(Acting)` tags, vague titles, missing department, location, start date, email.
- Traps: some managers are dropped from the data, and some people have no function signal. The correct answer for those is a blank.
- No leakage: random person IDs, shuffled rows, truth in separate files and a separate Snowflake schema.

## 3. Security and separation (Snowflake roles)

```mermaid
flowchart TD
  P["Pipeline role<br/>reads bronze, builds the rest"]
  V["Eval role<br/>reads gold and truth"]
  P --> B["BRONZE raw rows"]
  P --> M["MAPPING rules"]
  P --> S["SILVER structured"]
  P --> G["GOLD final edges"]
  V --> G
  V --> T["TRUTH answer key"]
```

The pipeline role cannot read `TRUTH`, so accuracy numbers cannot be inflated by the models seeing the answers. Login uses key-pair authentication
(the private key stays outside the repository; `profiles.yml` lives in `~/.dbt`; both are git-ignored).

## 4. Low-level design: dbt lineage

```mermaid
flowchart LR
  subgraph tp["Title parsing (silver)"]
    I["title_text_inputs"] --> NO["title_text_normalised"] --> TK["title_text_tokens"]
    TK --> FN["title_text_function"]
    TK --> RK["title_text_rank"]
    FN --> TP["silver_title_parsed"]
    RK --> TP
    TP --> EP["silver_employees_parsed"]
  end
  subgraph mm["Manager matching (silver)"]
    EP --> CA["silver_manager_candidates"]
    CA --> SE["silver_manager_seekers"]
    CA --> FE["silver_manager_candidate_features"]
    SE --> FE
  end
  subgraph go["Scoring (gold)"]
    FE --> SC["gold_manager_scores"]
    SC --> ED["gold_org_edges"]
  end
```

Helper models `title_typo_vocab` and `title_typo_variants` feed `title_text_tokens`.

### Model catalog

| Model | Layer | What it does | Reads |
|---|---|---|---|
| `title_text_inputs` | silver | distinct titles and departments (about 40k instead of 146k rows) | `BRONZE.EMPLOYEES` |
| `title_text_normalised` | silver | lowercase, parentheses and flags, separators | inputs |
| `title_typo_vocab` | silver | vocabulary of every word in the mapping phrases | 4 seeds |
| `title_typo_variants` | silver | one-slip variants (dropped, doubled, swapped letter) that point to one word | vocab |
| `title_text_tokens` | silver | words, abbreviation expansion, typo repair, segment number | normalised, abbreviations, variants |
| `title_text_function` | silver | longest non-weak keyword phrase wins; primary segment first | tokens, `function_keywords` |
| `title_text_rank` | silver | most senior tier wins; C-level detection; IC-role handling | tokens, `rank_keywords`, `ic_role_phrases`, `exec_titles` |
| `silver_title_parsed` | silver | decision order: missing, vague, C-level, CEO, title, then department | function, rank, fallback seeds |
| `silver_employees_parsed` | silver | parsed fields attached to every person | parsed, `BRONZE.EMPLOYEES` |
| `silver_manager_candidates` | silver | same company, more senior, same function within `max_rank_gap` (4), plus CEO and the owning C-level | employees, `exec_function_map` |
| `silver_manager_seekers` | silver | per person: exec, head or other; has same-function candidates; has an exec owner | candidates |
| `silver_manager_candidate_features` | silver | 23 numeric signals per pair (structure, rank, gap, nearest tier, start dates, name hint) | candidates, seekers, employees |
| `gold_manager_scores` | gold | score = sum of weight x signal; softmax with a "nobody" option | features, seekers, `manager_scoring_weights` |
| `gold_org_edges` | gold | one row per person: manager and confidence, or a blank with a reason | scores, employees; var `min_confidence` |

### Seed catalog (rules as data)

`title_abbreviations`, `function_keywords`, `rank_keywords`, `ic_role_phrases`, `exec_titles`, `vague_titles`, `missing_title_values`, `department_map`,
`exec_function_map` (which C-level owns which functions: a business assumption), `manager_scoring_weights` (27 numbers fitted offline).

## 5. Low-level design: algorithms

**Title parsing.** Normalise, expand abbreviations, repair typos (only when the repaired word is unique), then match the longest keyword phrase for function and the most senior tier for rank.
The department is a second opinion; when title and department disagree the title wins and the evidence label says so. Missing or contradictory evidence gives NULL, never a guess.

**Candidates.** For a person with a known function and rank: the CEO, the C-level who owns the function, and same-function people up to 4 rank levels above.

**Scoring.** For each person, every candidate and a "nobody in this list" option get a score `s = sum(weight_k x signal_k)`.
Probability = `exp(s) / sum(exp(s))` over that person's options. Signals include who the candidate is relative to the person's situation
(top of function, reports to exec or CEO), the candidate's rank and gap, whether it is the closest rank level, start-date order and the HR manager-name hint.

**Decision.** Show the best candidate only if its probability is at least `min_confidence` (0.971, chosen on validation companies for 98% precision). Otherwise leave the person blank
with one of: title not understood, no candidate managers, not confident enough. The company's top person is marked as the top.

```mermaid
flowchart TD
  A["Read title and department"] --> B{"Title understood?"}
  B -- "no" --> X1["Blank: title not understood"]
  B -- "yes" --> C["List candidate managers"]
  C --> D["Score each candidate plus nobody"]
  D --> E{"Best guess 97.1% or more sure?"}
  E -- "no" --> X2["Blank: not confident enough"]
  E -- "yes" --> F["Show the link"]
```

## 6. Quality: tests and checks

- 18 Python tests (generator determinism, structural invariants, no leakage, title-parser rules).
- 49 dbt tests: mapping-file uniqueness and allowed values, row-count parity between bronze and silver, probabilities sum to 1 per person, edges stay inside the company.
- Parity check: the Snowflake results were compared with the Python reference on every decision bucket and every accuracy row, and matched exactly.
- Website: logic tests and a click-through smoke test (Node), then a manual check in a browser.

## 7. Evaluation protocol

```mermaid
flowchart TD
  M["Main dataset, 520 companies"] --> TR["Train, 30%: fit the weights"]
  M --> VA["Validation, 30%: choose signals and cut-off"]
  M --> HO["Held out, 40%: shown in the app"]
  VA --> F1["Fresh dataset, seed 777: missed the 95% target"]
  VA --> F2["Fresh dataset, seed 2024: final test of the 98% policy"]
```

Companies are split by number. Final claims are made on freshly generated datasets with new seeds, because repeatedly looking at the same companies quietly inflates results.

## 8. Deployment

GitHub repository, public. The website is a static site (`app/`) deployed on Vercel (`https://org-chart-inference-ten.vercel.app/`) via `vercel.json` (`outputDirectory: "app"`) and `.vercelignore` (which excludes `/data/`, `/raw/`, `/dbt/`, `/src/`, `/scripts/`, `/tests/`, and `/docs/` while keeping `app/data/`). It reads precomputed JSON, calls no APIs and holds no secrets.
App data is regenerated with `dbt/analyses/export_for_app.sql` (run in Snowsight as the eval role) and `scripts/export_app_data.py`.

## 9. Design decisions and trade-offs

| Decision | Alternative | Why |
|---|---|---|
| Rules as seed tables | Rules hard-coded in SQL or Python | Readable and changeable without code; Python and SQL cannot drift apart |
| Prototype in Python, then port to dbt | Write SQL directly | Fast measuring and fixing against the truth; the Python version is the test oracle |
| Softmax with a "nobody" option | Pick the highest score | Confidence can be low when the candidate list looks wrong |
| Weights fitted offline, stored as a seed | Train inside the warehouse | Reproducible (`research/train_scoring.py`), inspectable, no ML runtime in SQL |
| 98% precision target | 95% | The brief says a wrong edge is worse than no edge; 95% was missed on unseen data |
| Truth in a separate schema and role | One schema | Makes "the pipeline never saw the answers" enforceable |
| Static site | Server with an API | No cost, no secrets, fast, and nothing to break during review |

## 10. Known limits

Coverage is low by design (about 9% of real links at 98% precision). Confidence is trustworthy at the top of the range but overstated in the middle.
The synthetic title vocabulary overlaps with the rules, so real data would give lower coverage. There is no LLM fallback, no Airflow scheduling and no chat interface yet; see `docs/WRITEUP.md`.
