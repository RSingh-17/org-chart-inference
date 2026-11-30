{#
  Step 9. Candidate managers: for each person, who COULD plausibly be their manager?
  No choosing yet. The goal is a short list that still contains the right answer.
  People with an unknown function or rank get no candidates (they stay blank), and
  managers with an unknown rank cannot be candidates: we never guess.
#}
with people as (
    select person_id, company_id, function_name, rank_level, exec_code
    from {{ ref('silver_employees_parsed') }}
),

seekers as (
    select * from people
    where function_name is not null and rank_level is not null and rank_level > 0
),

possible_managers as (
    select * from people where rank_level is not null
)

select
    s.company_id,
    s.person_id,
    m.person_id as manager_id,
    s.rank_level - m.rank_level as rank_gap,
    case
        when m.rank_level = 0 then 'ceo'
        when m.rank_level = 1 then 'exec_owner'
        else 'same_function'
    end as candidate_type
from seekers s
join possible_managers m
  on  m.company_id = s.company_id
  and m.person_id <> s.person_id
  and m.rank_level < s.rank_level
left join {{ ref('exec_function_map') }} x
  on  x.exec_code = m.exec_code
  and x.function_name = s.function_name
where m.rank_level = 0
   or (m.rank_level = 1 and x.exec_code is not null)
   or (m.function_name = s.function_name
       and s.rank_level - m.rank_level <= {{ var('max_rank_gap') }})