{#
  Step 10b. Turn every (person, candidate manager) pair into numbers the scoring step can weigh.
  Only signals that earned their place when measured on separate validation companies are used:
  structure and rank, the HR manager-name hint, and start dates. (Team words and location did not help.)
#}
with cands as (
    select company_id, person_id, manager_id, rank_gap, candidate_type
    from {{ ref('silver_manager_candidates') }}
),

people as (
    select
        person_id,
        rank_level,
        {{ name_key('full_name') }}          as name_key,
        {{ name_key('manager_name_hint') }}  as hint_key,
        {{ start_year('start_date') }}       as start_year,
        {{ start_month('start_date') }}      as start_month
    from {{ ref('silver_employees_parsed') }}
),

fn_tiers as (       -- among same-function candidates: 1 = closest rank above the person, 2 = next one up
    select person_id, manager_rank,
           dense_rank() over (partition by person_id order by manager_rank desc) as tier
    from (
        select distinct c.person_id, m.rank_level as manager_rank
        from cands c join people m on m.person_id = c.manager_id
        where c.candidate_type = 'same_function'
    )
),

paired as (
    select
        c.company_id, c.person_id, c.manager_id, c.candidate_type, c.rank_gap,
        k.seeker_bucket, k.has_fn, k.has_exec,
        m.rank_level as m_rank,
        t.tier,
        s.hint_key,
        m.name_key as m_name_key,
        case
            when m.start_year is null or s.start_year is null then null
            when m.start_year <> s.start_year then m.start_year < s.start_year
            when m.start_month is null or s.start_month is null or m.start_month = s.start_month then null
            else m.start_month < s.start_month
        end as mgr_is_earlier
    from cands c
    join {{ ref('silver_manager_seekers') }} k on k.person_id = c.person_id
    join people s on s.person_id = c.person_id
    join people m on m.person_id = c.manager_id
    left join fn_tiers t on t.person_id = c.person_id and t.manager_rank = m.rank_level
                        and c.candidate_type = 'same_function'
)

select
    company_id, person_id, manager_id, candidate_type, rank_gap,

    -- who the candidate is, given the person's situation
    iff(candidate_type = 'ceo' and not has_fn and seeker_bucket = 'exec',  1, 0) as ceo_top_exec,
    iff(candidate_type = 'ceo' and not has_fn and seeker_bucket = 'head',  1, 0) as ceo_top_head,
    iff(candidate_type = 'ceo' and not has_fn and seeker_bucket = 'other', 1, 0) as ceo_top_other,
    iff(candidate_type = 'ceo' and has_fn, 1, 0)                                  as ceo_inner,
    iff(candidate_type = 'exec_owner' and not has_fn and seeker_bucket = 'head',  1, 0) as exec_top_head,
    iff(candidate_type = 'exec_owner' and not has_fn and seeker_bucket = 'other', 1, 0) as exec_top_other,
    iff(candidate_type = 'exec_owner' and has_fn, 1, 0)                           as exec_inner,
    iff(candidate_type = 'ceo' and has_exec, 1, 0)                                as ceo_exec_avail,

    -- seniority of the candidate (same-function candidates only)
    iff(candidate_type = 'same_function' and m_rank = 2, 1, 0) as r2,
    iff(candidate_type = 'same_function' and m_rank = 3, 1, 0) as r3,
    iff(candidate_type = 'same_function' and m_rank = 4, 1, 0) as r4,
    iff(candidate_type = 'same_function' and m_rank = 5, 1, 0) as r5,
    iff(candidate_type = 'same_function' and m_rank = 6, 1, 0) as r6,

    -- how many ranks above the person
    iff(candidate_type = 'same_function' and rank_gap = 1, 1, 0) as gap1,
    iff(candidate_type = 'same_function' and rank_gap = 2, 1, 0) as gap2,
    iff(candidate_type = 'same_function' and rank_gap = 3, 1, 0) as gap3,
    iff(candidate_type = 'same_function' and rank_gap = 4, 1, 0) as gap4,

    -- closest and second-closest rank level above the person
    iff(candidate_type = 'same_function' and tier = 1, 1, 0) as nearest,
    iff(candidate_type = 'same_function' and tier = 2, 1, 0) as nearest2,

    -- start dates: managers usually started before their reports
    case when mgr_is_earlier = true  then 1 else 0 end as mgr_earlier,
    case when mgr_is_earlier = false then 1 else 0 end as mgr_later,

    -- the HR system sometimes names the manager (correct about 88% of the time)
    case when hint_key is not null and m_name_key = hint_key then 1 else 0 end as hint_match,
    case when hint_key is not null and (m_name_key is null or m_name_key <> hint_key) then 1 else 0 end as hint_conflict
from paired
