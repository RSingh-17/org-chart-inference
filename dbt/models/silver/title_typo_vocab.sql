{#
  Step 3a. The vocabulary: every word that appears in any mapping phrase.
  Words of 5+ letters can be the TARGET of a typo repair; shorter words are never "repaired" into something else.
#}
with phrases as (
    select phrase from {{ ref('function_keywords') }}
    union all select phrase from {{ ref('rank_keywords') }}
    union all select phrase from {{ ref('exec_titles') }}
    union all select expansion from {{ ref('title_abbreviations') }}
)

select distinct
    s.value::string        as word,
    length(s.value) >= 5   as is_vocab
from phrases p, lateral split_to_table(p.phrase, ' ') s
where s.value <> ''
