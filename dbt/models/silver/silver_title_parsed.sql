{#
  Step 7. Put it together: one row per distinct (job_title, department) pair.
  Same decision order as TitleParser.parse in Python:
    missing -> vague -> C-level -> (CEO) -> title function / rank -> department as a second opinion.
  If the evidence is missing or contradictory, the answer is NULL. Never guess.
#}
with pairs as (
    select
        coalesce(job_title, '')  as job_title,
        coalesce(department, '') as department
    from {{ source('bronze', 'employees') }}
    group by 1, 2
),

keyed as (
    select
        job_title, department,
        md5('title|' || job_title)        as title_id,
        md5('department|' || department)  as dept_id,
        lower(trim(job_title))            as title_lc,
        lower(trim(department))           as dept_lc
    from pairs
),

title_norm as (                      -- the whole normalised title as one string (for the "vague" check)
    select text_id, listagg(token, ' ') within group (order by pos) as norm_full
    from {{ ref('title_text_tokens') }}
    group by text_id
),

dept_function as (
    select
        d.dept_id,
        case
            when d.dept_lc = '' then null
            when dm.department is not null then iff(dm.function_name = 'Executive', null, dm.function_name)
            else f.fn_full
        end as dept_function
    from (select distinct dept_id, dept_lc from keyed) d
    left join {{ ref('department_map') }} dm on dm.department = d.dept_lc
    left join {{ ref('title_text_function') }} f on f.text_id = d.dept_id
),

joined as (
    select
        k.job_title, k.department,
        (k.title_lc = '' or mp.placeholder is not null)           as is_missing,
        (vg.title is not null)                                    as is_vague,
        tr.rank_level, tr.rank_confidence, tr.exec_code,
        coalesce(tf.fn_primary, tf.fn_full)                       as title_function,
        df.dept_function,
        n.flag_acting, n.flag_interim, n.flag_contract
    from keyed k
    left join {{ ref('missing_title_values') }} mp on mp.placeholder = k.title_lc
    left join title_norm tn                        on tn.text_id = k.title_id
    left join {{ ref('vague_titles') }} vg         on vg.title = coalesce(tn.norm_full, '')
    left join {{ ref('title_text_function') }} tf  on tf.text_id = k.title_id
    left join {{ ref('title_text_rank') }} tr      on tr.text_id = k.title_id
    left join {{ ref('title_text_normalised') }} n on n.text_id = k.title_id
    left join dept_function df                     on df.dept_id = k.dept_id
),

flagged as (
    select
        *,
        (is_missing or is_vague)                                              as no_title_info,
        (not (is_missing or is_vague)) and exec_code is not null              as is_exec,
        (not (is_missing or is_vague)) and exec_code is null and rank_level = 0 as is_ceo
    from joined
)

select
    job_title,
    department,
    case when is_missing then 'missing' when is_vague then 'vague' else 'ok' end as title_status,

    case
        when is_exec or is_ceo then 'Executive'
        when not no_title_info and title_function is not null then title_function
        else dept_function
    end as function_name,

    case
        when is_exec or is_ceo then 'exec_title'
        when not no_title_info and title_function is not null and dept_function is not null
            then iff(title_function = dept_function, 'agree', 'title_over_dept')
        when not no_title_info and title_function is not null then 'title_only'
        when dept_function is not null then 'dept_only'
        else 'none'
    end as function_source,

    case when no_title_info then null when is_exec then 1 else rank_level end as rank_level,
    case when no_title_info then 'none' when is_exec then 'high' else rank_confidence end as rank_confidence,

    case when is_exec then exec_code end as exec_code,
    coalesce(flag_acting, false)   as flag_acting,
    coalesce(flag_interim, false)  as flag_interim,
    coalesce(flag_contract, false) as flag_contract
from flagged
