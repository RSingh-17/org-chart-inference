{#
  Step 10a. One row per person we are trying to find a manager for, plus facts about their situation.
    seeker_bucket: exec (C-level), head (VP/Head or Director) or other
    has_fn:   at least one same-function person is senior enough to be the manager
              (if not, this person is the top of their function and reports to an exec or the CEO)
    has_exec: a C-level who owns this person's function exists
#}
select
    c.person_id,
    c.company_id,
    case
        when p.rank_level = 1 then 'exec'
        when p.rank_level in (2, 3) then 'head'
        else 'other'
    end as seeker_bucket,
    count_if(c.candidate_type = 'same_function') > 0 as has_fn,
    count_if(c.candidate_type = 'exec_owner') > 0     as has_exec
from {{ ref('silver_manager_candidates') }} c
join {{ ref('silver_employees_parsed') }} p on p.person_id = c.person_id
group by c.person_id, c.company_id, p.rank_level
