{#
  Step 4. Cut the normalised text into words (tokens), expand abbreviations, repair typos.
  Output: one row per word, with its position and "segment" (0 = before the first comma).
#}
with raw_tokens as (
    select
        n.text_id,
        row_number() over (partition by n.text_id order by t.index) as raw_pos,
        t.value::string as token
    from {{ ref('title_text_normalised') }} n, lateral split_to_table(n.norm_text, ' ') t
    where t.value <> ''
),

with_segment as (
    select
        text_id, raw_pos, token,
        sum(iff(token = ',', 1, 0)) over (
            partition by text_id order by raw_pos rows between unbounded preceding and current row
        ) as seg_no
    from raw_tokens
),

expanded as (                       -- "sr" -> "senior", "vp" -> "vice president"
    select w.text_id, w.raw_pos, w.seg_no, coalesce(a.expansion, w.token) as exp_text
    from with_segment w
    left join {{ ref('title_abbreviations') }} a on a.token = w.token
    where w.token <> ','
),

words as (
    select e.text_id, e.raw_pos, e.seg_no, s.index as sub_pos, s.value::string as word
    from expanded e, lateral split_to_table(e.exp_text, ' ') s
    where s.value <> ''
),

known_short as (                    -- short real words and abbreviations are never "repaired"
    select word from {{ ref('title_typo_vocab') }} where not is_vocab
    union
    select token from {{ ref('title_abbreviations') }}
),

repaired as (
    select
        w.text_id, w.raw_pos, w.sub_pos, w.seg_no,
        case
            when length(w.word) >= 4
             and regexp_like(w.word, '[a-z]+')
             and v.word is null
             and ks.word is null
            then coalesce(tv.vocab_word, w.word)
            else w.word
        end as token
    from words w
    left join {{ ref('title_typo_vocab') }} v   on v.word = w.word and v.is_vocab
    left join known_short ks                    on ks.word = w.word
    left join {{ ref('title_typo_variants') }} tv on tv.variant = w.word
)

select
    text_id,
    row_number() over (partition by text_id order by raw_pos, sub_pos) as pos,
    token,
    seg_no
from repaired
