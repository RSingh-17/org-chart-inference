-- The SQL phrase matcher looks at 1-, 2- and 3-word phrases. A longer phrase in a mapping file would never match.
select 'function_keywords' as seed, phrase from {{ ref('function_keywords') }} where array_size(split(phrase, ' ')) > 3
union all
select 'rank_keywords', phrase from {{ ref('rank_keywords') }} where array_size(split(phrase, ' ')) > 3
union all
select 'exec_titles', phrase from {{ ref('exec_titles') }} where array_size(split(phrase, ' ')) > 3
union all
select 'ic_role_phrases', phrase from {{ ref('ic_role_phrases') }} where array_size(split(phrase, ' ')) > 3
