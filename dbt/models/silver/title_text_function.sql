{#
  Step 5. Which function (Engineering, Sales, ...) does a piece of text point to?
  Rule: the LONGEST non-weak keyword phrase wins; ties go to the leftmost word; weak keywords
  ("engineer", "product") are only a last resort.
  For titles we look at the part before the first comma first, then at the whole title.
#}
with t as (
    select text_id, pos, token, seg_no from {{ ref('title_text_tokens') }}
),

ngrams as (
    select text_id, pos as start_pos, 1 as n, token as phrase, seg_no as end_seg from t
    union all
    select a.text_id, a.pos, 2, a.token || ' ' || b.token, b.seg_no
    from t a join t b on b.text_id = a.text_id and b.pos = a.pos + 1
    union all
    select a.text_id, a.pos, 3, a.token || ' ' || b.token || ' ' || c.token, c.seg_no
    from t a
    join t b on b.text_id = a.text_id and b.pos = a.pos + 1
    join t c on c.text_id = a.text_id and c.pos = a.pos + 2
),

matches as (
    select g.text_id, g.start_pos, g.n, g.end_seg, k.function_name, k.weak
    from ngrams g join {{ ref('function_keywords') }} k on k.phrase = g.phrase
),

best_primary as (
    select text_id, function_name from (
        select text_id, function_name,
               row_number() over (partition by text_id order by weak, -n, start_pos) as rn
        from matches where end_seg = 0
    ) where rn = 1
),

best_full as (
    select text_id, function_name from (
        select text_id, function_name,
               row_number() over (partition by text_id order by weak, -n, start_pos) as rn
        from matches
    ) where rn = 1
)

select
    i.text_id,
    p.function_name as fn_primary,
    f.function_name as fn_full
from {{ ref('title_text_inputs') }} i
left join best_primary p on p.text_id = i.text_id
left join best_full    f on f.text_id = i.text_id
