{#
  Step 8. Every employee, with the parsed title attached. This is what the manager-matching step will read.
#}
select
    e.person_id,
    e.company_id,
    e.full_name,
    e.job_title,
    e.department,
    e.location,
    e.start_date,
    e.email,
    e.source_system,
    e.manager_name_hint,
    p.title_status,
    p.function_name,
    p.function_source,
    p.rank_level,
    p.rank_confidence,
    p.exec_code,
    p.flag_acting,
    p.flag_interim,
    p.flag_contract
from {{ source('bronze', 'employees') }} e
join {{ ref('silver_title_parsed') }} p
  on p.job_title  = coalesce(e.job_title, '')
 and p.department = coalesce(e.department, '')
