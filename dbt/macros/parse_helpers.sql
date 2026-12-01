{#
  Small reusable SQL snippets. A macro is a template: {{ name_key('some_column') }} pastes the expression
  below into the query with the column name filled in.
#}

{# "Priya Sharma", "Sharma, Priya", "P. Sharma", "priya sharma"  ->  "sharma|p"  (last name | first initial) #}
{% macro name_key(col) -%}
(case
    when {{ col }} is null or trim({{ col }}) = '' then null
    when contains({{ col }}, ',') then
        iff(trim(split_part(lower({{ col }}), ',', 1)) = '' or trim(split_part(lower({{ col }}), ',', 2)) = '',
            null,
            trim(split_part(lower({{ col }}), ',', 1)) || '|' || left(trim(split_part(lower({{ col }}), ',', 2)), 1))
    else
        iff(regexp_count(trim(lower({{ col }})), ' ') = 0,
            null,
            regexp_substr(trim(lower({{ col }})), '[^ ]+$') || '|' || left(trim(lower({{ col }})), 1))
end)
{%- endmacro %}

{# start dates come as 2019-03-01, Mar 2019, 03/2019 or just 2019 #}
{% macro start_year(col) -%}
{%- set c = 'trim(' ~ col ~ ')' -%}
(case
    when regexp_like({{ c }}, $$\d{4}-\d{2}-\d{2}$$) then left({{ c }}, 4)::int
    when regexp_like({{ c }}, $$[A-Za-z]{3} \d{4}$$) then right({{ c }}, 4)::int
    when regexp_like({{ c }}, $$\d{2}/\d{4}$$) then right({{ c }}, 4)::int
    when regexp_like({{ c }}, $$\d{4}$$) then {{ c }}::int
end)
{%- endmacro %}

{% macro start_month(col) -%}
{%- set c = 'trim(' ~ col ~ ')' -%}
(case
    when regexp_like({{ c }}, $$\d{4}-\d{2}-\d{2}$$) then substr({{ c }}, 6, 2)::int
    when regexp_like({{ c }}, $$[A-Za-z]{3} \d{4}$$) then
        case lower(left({{ c }}, 3))
            when 'jan' then 1 when 'feb' then 2 when 'mar' then 3 when 'apr' then 4 when 'may' then 5 when 'jun' then 6
            when 'jul' then 7 when 'aug' then 8 when 'sep' then 9 when 'oct' then 10 when 'nov' then 11 when 'dec' then 12
        end
    when regexp_like({{ c }}, $$\d{2}/\d{4}$$) then left({{ c }}, 2)::int
end)
{%- endmacro %}
