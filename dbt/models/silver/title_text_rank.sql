{#
  Step 6. Seniority rank of a title (0 = CEO ... 7 = junior), plus C-level detection.
  Rules (see docs/mapping-notes.md):
    - role names such as "product manager" are individual-contributor roles, not a rank
    - longer phrases claim their words first ("vice president" must not also count as "president")
    - the MOST SENIOR matching tier wins; "junior"-type words only count if nothing else matched
    - no rank word at all = individual contributor (6); with LOW confidence if it was an ambiguous role name
#}
with t as (
    select text_id, pos, token from {{ ref('title_text_tokens') }}
),

ngrams as (
    select text_id, pos as start_pos, pos as end_pos, 1 as n, token as phrase from t
    union all
    select a.text_id, a.pos, b.pos, 2, a.token || ' ' || b.token
    from t a join t b on b.text_id = a.text_id and b.pos = a.pos + 1
    union all
    select a.text_id, a.pos, c.pos, 3, a.token || ' ' || b.token || ' ' || c.token
    from t a
    join t b on b.text_id = a.text_id and b.pos = a.pos + 1
    join t c on c.text_id = a.text_id and c.pos = a.pos + 2
),

role_spans as (
    select g.text_id, g.start_pos, g.end_pos
    from ngrams g join {{ ref('ic_role_phrases') }} r on r.phrase = g.phrase
),

had_role as (
    select distinct text_id from role_spans
),

rank_matches as (
    select g.text_id, g.start_pos, g.end_pos, g.n, r.rank_level, r.confidence
    from ngrams g
    join {{ ref('rank_keywords') }} r on r.phrase = g.phrase
    where not exists (
        select 1 from role_spans ro
        where ro.text_id = g.text_id and ro.start_pos <= g.end_pos and ro.end_pos >= g.start_pos
    )
),

kept as (                           -- drop a match if a LONGER match overlaps it
    select a.*
    from rank_matches a
    where not exists (
        select 1 from rank_matches b
        where b.text_id = a.text_id and b.n > a.n
          and b.start_pos <= a.end_pos and a.start_pos <= b.end_pos
    )
),

senior as (
    select text_id, rank_level, confidence from (
        select text_id, rank_level, confidence,
               row_number() over (partition by text_id order by rank_level, -n, start_pos) as rn
        from kept where rank_level <> 7
    ) where rn = 1
),

junior as (
    select text_id, rank_level, confidence from (
        select text_id, rank_level, confidence,
               row_number() over (partition by text_id order by n desc, start_pos) as rn
        from kept where rank_level = 7
    ) where rn = 1
),

exec_match as (
    select text_id, exec_code from (
        select g.text_id, e.exec_code,
               row_number() over (partition by g.text_id order by g.start_pos, -g.n) as rn
        from ngrams g join {{ ref('exec_titles') }} e on e.phrase = g.phrase
    ) where rn = 1
)

select
    i.text_id,
    coalesce(s.rank_level, j.rank_level, 6) as rank_level,
    case
        when s.text_id is not null then s.confidence
        when j.text_id is not null then j.confidence
        when h.text_id is not null then 'low'
        else 'medium'
    end as rank_confidence,
    x.exec_code
from {{ ref('title_text_inputs') }} i
left join senior     s on s.text_id = i.text_id
left join junior     j on j.text_id = i.text_id
left join had_role   h on h.text_id = i.text_id
left join exec_match x on x.text_id = i.text_id
