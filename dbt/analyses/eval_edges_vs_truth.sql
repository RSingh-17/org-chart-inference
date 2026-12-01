-- Query 1 (any role): what did the pipeline decide? Expected counts (Python reference):
--   edge 12,837 / blank: not confident enough 116,449 / blank: title not understood 16,338
--   / top of company 507 / blank: no candidate managers 152
select decision, count(*) as people
from ORG_CHART.GOLD.GOLD_ORG_EDGES
group by 1 order by 2 desc;

-- Query 2 (ACCOUNTADMIN or EVAL_ROLE: reads TRUTH): how right are the edges?
-- Only companies whose number ends in 6, 7, 8 or 9: the weights were NOT fitted on these.
-- Expected: edges_given 5,066 / correct 5,020 / wrong 46 / precision 99.1 / coverage 8.9 / true_edges 56,193 / people 57,626
select
    count_if(e.manager_id is not null)                                           as edges_given,
    count_if(e.manager_id = t.true_manager_id)                                   as correct,
    count_if(e.manager_id is not null) - count_if(e.manager_id = t.true_manager_id) as wrong,
    round(100 * correct / nullif(edges_given, 0), 1)                             as precision_pct,
    count_if(t.edge_status = 'resolved')                                         as true_edges,
    round(100 * correct / nullif(true_edges, 0), 1)                              as coverage_pct,
    count_if(t.edge_status <> 'root')                                            as people,
    round(1000 * wrong / nullif(people, 0), 1)                                   as wrong_per_1000_people
from ORG_CHART.GOLD.GOLD_ORG_EDGES e
join ORG_CHART.TRUTH.EDGES t on t.person_id = e.person_id
where try_to_number(substr(e.company_id, 2)) % 10 >= 6;
