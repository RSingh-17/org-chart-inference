-- Run in Snowsight with role ACCOUNTADMIN or EVAL_ROLE (PIPELINE_ROLE cannot read TRUTH, by design).
-- Same numbers as scripts/eval_title_parser.py.
select
    count(*)                                                                                   as people,
    round(100 * count_if(s.function_name is not null) / count(*), 1)                           as function_coverage_pct,
    round(100 * count_if(s.function_name = t.true_function) / nullif(count_if(s.function_name is not null), 0), 1) as function_accuracy_pct,
    round(100 * count_if(s.rank_level is not null) / count(*), 1)                              as rank_coverage_pct,
    round(100 * count_if(s.rank_level = t.true_rank) / nullif(count_if(s.rank_level is not null), 0), 1)           as rank_exact_pct,
    round(100 * count_if(abs(s.rank_level - t.true_rank) <= 1) / nullif(count_if(s.rank_level is not null), 0), 1) as rank_within1_pct
from ORG_CHART.SILVER.SILVER_EMPLOYEES_PARSED s
join ORG_CHART.TRUTH.PEOPLE t on t.person_id = s.person_id;
