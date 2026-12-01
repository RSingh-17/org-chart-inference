-- A shown manager must be someone else, in the same company. Returns rows only if something is wrong.
select e.person_id, e.manager_id
from {{ ref('gold_org_edges') }} e
left join {{ ref('silver_employees_parsed') }} m on m.person_id = e.manager_id
where e.manager_id is not null
  and (e.manager_id = e.person_id or m.company_id <> e.company_id)
