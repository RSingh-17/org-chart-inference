{#
  Step 2. Normalise the text (mirrors TitleParser.normalise in Python).
    - lowercase, trim
    - take (parentheses) out of the main text; remember Acting / Interim / Contract flags
    - protect r&d and fp&a, turn "and" into "&", turn separators , | / - and " & " into a comma marker
    - remove dots
#}
with base as (
    select text_id, text_kind, raw_text, lower(trim(raw_text)) as t0
    from {{ ref('title_text_inputs') }}
),

stripped as (
    select
        *,
        regexp_replace(t0, $$\([^)]*\)$$, ' ') as t1,
        regexp_like(t0, $$.*\([^)]*acting[^)]*\).*$$)   as flag_acting,
        regexp_like(t0, $$.*\([^)]*interim[^)]*\).*$$)  as flag_interim,
        regexp_like(t0, $$.*\([^)]*contract[^)]*\).*$$) as flag_contract
    from base
)

select
    text_id,
    text_kind,
    raw_text,
    replace(
        regexp_replace(
            replace(replace(replace(t1, 'r&d', 'rnd'), 'fp&a', 'fpa'), ' and ', ' & '),
            $$[,|/-]+|\s&\s$$, ' , '),
        '.', ' ') as norm_text,
    flag_acting,
    flag_interim,
    flag_contract
from stripped
