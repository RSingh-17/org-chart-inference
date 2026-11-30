select person_id, manager_id, count(*) as n
from {{ ref('silver_manager_candidates') }}
group by 1, 2
having count(*) > 1