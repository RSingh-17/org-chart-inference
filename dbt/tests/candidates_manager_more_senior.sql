select c.person_id, c.manager_id
from {{ ref('silver_manager_candidates') }} c
join {{ ref('silver_employees_parsed') }} p on p.person_id = c.person_id
join {{ ref('silver_employees_parsed') }} m on m.person_id = c.manager_id
where m.rank_level >= p.rank_level or m.company_id <> p.company_id