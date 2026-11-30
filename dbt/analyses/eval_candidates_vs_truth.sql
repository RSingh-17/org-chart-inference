-- Query 1 (any role): rows by candidate type
select candidate_type, count(*) as candidate_rows
from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATES
group by 1 order by 1;

-- Query 2 (ACCOUNTADMIN or EVAL_ROLE only, because it reads TRUTH): is the true manager on the list?
select
    count(*) as true_edges,
    count_if(c.manager_id is not null) as found,
    round(100 * count_if(c.manager_id is not null) / count(*), 1) as recall_pct
from ORG_CHART.TRUTH.EDGES e
left join ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATES c
  on c.person_id = e.person_id and c.manager_id = e.true_manager_id
where e.edge_status = 'resolved';