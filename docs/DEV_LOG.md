# Development log: how this was built

I built this with an AI pair programmer (Claude) for design, code and review, and I ran, checked and decided. The pattern was the same each day:
**prototype in Python, measure against the hidden truth, port to dbt SQL, verify that Snowflake gives identical numbers.**

## Day by day

| Day | What was built | How it was checked |
|---|---|---|
| 1 | Data generator that builds the true tree first, then messy rows; validator; tests | 7 tests; validator checks one CEO per company, no cycles, managers more senior, no truth columns in bronze |
| 2 | Title parser with rules as data (8 seed tables), measured against truth; SQL port in dbt | 18 tests; error-analysis rounds; Snowflake counts identical to Python on all 22 buckets |
| 3 | Candidate managers, scoring model, gold edges, with a held-out evaluation protocol | `dbt build` 73 of 73; accuracy tables identical between Python and Snowflake |
| 4 | Static web app, deployed on Vercel | logic tests and a click-through smoke test with a stand-in browser; then checked by hand in a real browser |

## Where the evidence overturned my first idea

- **First title-parser run looked too good.** A sample row showed "VP of Sales" parsed as CEO (the word "president" inside "vice president"). Fixed so longer phrases claim their words first.
- **Error analysis found three real gaps** (`Network Eng.`, `Head - Sales`, short-word typos). One limit cannot be fixed by rules (`Customer Success Manager` is a manager at some companies), so the parser now flags it as low confidence instead of guessing.
- **A typo-repair method that cannot run in Snowflake.** I changed the Python version to match the SQL-friendly method, which also fixed 6 cases.
- **Candidate recall:** a rank gap of 3 gave 77.9%, 4 gave 81.9%, 6 gave nothing more. I chose 4.
- **Signals I expected to help did not.** Team words and location added nothing on validation companies, so they were dropped. Start dates, which looked harmful in one comparison, helped once the structure features were fixed.
- **A model flaw found by breaking results down by seniority:** C-levels were nearly never answered although the CEO was always right. The fix was to let the model know who is asking.
- **A missed target:** 94.4% against a 95% goal on the first unseen dataset. I raised the goal to 98% before looking at new data.
- **Not fooling myself:** after tuning on the same companies repeatedly, I generated new datasets with different seeds for the final test.

## What I decided

Snowflake and dbt as the warehouse (a hiring requirement worth showing), key-pair login after finding that password login is being phased out, a learning-first workflow (edit files myself and read
every change in `git diff`), and a 98% precision target. What I did myself: created the Snowflake account and roles, ran every build and check, and compared every number to the Python reference.

## Not done

No LLM step, no Airflow DAG, no chat interface. See `docs/WRITEUP.md` for why those are listed as next steps.
