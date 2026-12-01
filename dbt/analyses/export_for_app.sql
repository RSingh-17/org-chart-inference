-- Run in Snowsight as ACCOUNTADMIN or EVAL_ROLE (it reads TRUTH, which the pipeline role cannot).
-- Then download the result as CSV (the download arrow above the results) and save it as raw/edges.csv
-- in the project folder. The app builder script turns it into the files the website loads.
select
    e.person_id,
    e.company_id,
    c.company_name,
    c.industry,
    e.full_name,
    e.job_title,
    e.function_name,
    e.rank_level,
    e.best_candidate_id,
    e.best_candidate_confidence,
    e.decision,
    t.true_manager_id,
    t.edge_status
from ORG_CHART.GOLD.GOLD_ORG_EDGES e
join ORG_CHART.BRONZE.COMPANIES c on c.company_id = e.company_id
join ORG_CHART.TRUTH.EDGES t on t.person_id = e.person_id
order by e.company_id, e.person_id;
