{#
  Step 12. The answer: one row per person. Either a manager with a confidence, or a blank with a reason.
  A manager is shown only if confidence >= min_confidence (set in dbt_project.yml).
  The threshold comes from validation companies, not from a guess. A wrong edge is worse than no edge.
#}
with ranked as (
    select
        person_id,
        candidate_id as manager_id,
        candidate_type,
        probability as confidence,
        row_number() over (partition by person_id order by probability desc, candidate_id) as rn
    from {{ ref('gold_manager_scores') }}
    where candidate_id is not null
),

best as (
    select * from ranked where rn = 1
)

select
    e.person_id,
    e.company_id,
    e.full_name,
    e.job_title,
    e.function_name,
    e.rank_level,
    case when b.confidence >= {{ var('min_confidence') }} then b.manager_id end as manager_id,
    case when b.confidence >= {{ var('min_confidence') }} then b.candidate_type end as manager_source,
    b.manager_id as best_candidate_id,
    b.confidence as best_candidate_confidence,
    case
        when e.rank_level = 0 then 'top of company'
        when e.function_name is null or e.rank_level is null then 'blank: title not understood'
        when b.person_id is null then 'blank: no candidate managers'
        when b.confidence >= {{ var('min_confidence') }} then 'edge'
        else 'blank: not confident enough'
    end as decision
from {{ ref('silver_employees_parsed') }} e
left join best b on b.person_id = e.person_id
