-- Run in Snowsight (role PIPELINE_ROLE or ACCOUNTADMIN). Compare with the numbers in docs/mapping-notes.md.
select 'function_source' as metric, function_source as value, count(*) as people
from ORG_CHART.SILVER.SILVER_EMPLOYEES_PARSED group by 1, 2
union all
select 'title_status', title_status, count(*) from ORG_CHART.SILVER.SILVER_EMPLOYEES_PARSED group by 1, 2
union all
select 'rank_level', coalesce(to_varchar(rank_level), 'NULL'), count(*) from ORG_CHART.SILVER.SILVER_EMPLOYEES_PARSED group by 1, 2
union all
select 'rank_confidence', rank_confidence, count(*) from ORG_CHART.SILVER.SILVER_EMPLOYEES_PARSED group by 1, 2
order by 1, 2;
