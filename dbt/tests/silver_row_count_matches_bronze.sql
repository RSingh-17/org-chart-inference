-- Fails (returns a row) if the silver table has a different number of people than bronze:
-- that would mean the join dropped or duplicated somebody.
select b.n as bronze_rows, s.n as silver_rows
from (select count(*) as n from {{ source('bronze', 'employees') }}) b,
     (select count(*) as n from {{ ref('silver_employees_parsed') }}) s
where b.n <> s.n
