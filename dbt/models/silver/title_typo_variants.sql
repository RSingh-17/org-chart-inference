{#
  Step 3b. For each vocabulary word, every way a typist could mangle it by ONE slip:
  drop a letter, double a letter, or swap two neighbouring letters.
  A variant is kept only if it points to exactly ONE vocabulary word. If it is ambiguous, we do not repair it.
#}
with vocab as (
    select word from {{ ref('title_typo_vocab') }} where is_vocab
),

positions as (
    select row_number() over (order by seq4()) as i
    from table(generator(rowcount => 40))
),

variants as (
    -- dropped letter
    select v.word, substr(v.word, 1, p.i - 1) || substr(v.word, p.i + 1) as variant
    from vocab v join positions p on p.i <= length(v.word)
    union all
    -- doubled letter
    select v.word, substr(v.word, 1, p.i) || substr(v.word, p.i, 1) || substr(v.word, p.i + 1)
    from vocab v join positions p on p.i <= length(v.word)
    union all
    -- swapped neighbours
    select v.word, substr(v.word, 1, p.i - 1) || substr(v.word, p.i + 1, 1) || substr(v.word, p.i, 1) || substr(v.word, p.i + 2)
    from vocab v join positions p on p.i < length(v.word)
)

select variant, min(word) as vocab_word
from variants
where variant <> word and length(variant) >= 4
group by variant
having count(distinct word) = 1
