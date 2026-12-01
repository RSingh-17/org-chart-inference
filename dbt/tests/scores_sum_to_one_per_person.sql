-- Probabilities for each person must add up to 1. Returns rows only if something is wrong.
select person_id, sum(probability) as total
from {{ ref('gold_manager_scores') }}
group by person_id
having abs(sum(probability) - 1) > 0.000001
