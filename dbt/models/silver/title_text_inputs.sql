{#
  Step 1. Every distinct piece of free text we need to understand: job titles AND department strings.
  Parsing the DISTINCT values once (about 60k) instead of every employee row (146k) keeps this cheap,
  and it will matter even more at real scale.
#}
with from_employees as (
    select coalesce(job_title, '')  as job_title,
           coalesce(department, '') as department
    from {{ source('bronze', 'employees') }}
)

select md5('title|' || job_title) as text_id, 'title' as text_kind, job_title as raw_text
from from_employees
group by job_title

union all

select md5('department|' || department), 'department', department
from from_employees
group by department
