{#
  Step 11. Score every candidate and turn the scores into probabilities.
  score = sum of (signal x learned weight). The weights live in the seed manager_scoring_weights:
  they were fitted offline on a labelled sample (30% of companies), then stored as data.
  Every person also gets a "nobody in this list" option, so confidence can be LOW when the list looks wrong.
  probability = exp(score) / sum of exp(score) over that person's options (a softmax).
#}
with w as (
    select
        max(iff(feature = 'ceo_top_exec', weight, null)) as ceo_top_exec,
        max(iff(feature = 'ceo_top_head', weight, null)) as ceo_top_head,
        max(iff(feature = 'ceo_top_other', weight, null)) as ceo_top_other,
        max(iff(feature = 'ceo_inner', weight, null)) as ceo_inner,
        max(iff(feature = 'exec_top_head', weight, null)) as exec_top_head,
        max(iff(feature = 'exec_top_other', weight, null)) as exec_top_other,
        max(iff(feature = 'exec_inner', weight, null)) as exec_inner,
        max(iff(feature = 'ceo_exec_avail', weight, null)) as ceo_exec_avail,
        max(iff(feature = 'r2', weight, null)) as r2,
        max(iff(feature = 'r3', weight, null)) as r3,
        max(iff(feature = 'r4', weight, null)) as r4,
        max(iff(feature = 'r5', weight, null)) as r5,
        max(iff(feature = 'r6', weight, null)) as r6,
        max(iff(feature = 'gap1', weight, null)) as gap1,
        max(iff(feature = 'gap2', weight, null)) as gap2,
        max(iff(feature = 'gap3', weight, null)) as gap3,
        max(iff(feature = 'gap4', weight, null)) as gap4,
        max(iff(feature = 'nearest', weight, null)) as nearest,
        max(iff(feature = 'nearest2', weight, null)) as nearest2,
        max(iff(feature = 'mgr_earlier', weight, null)) as mgr_earlier,
        max(iff(feature = 'mgr_later', weight, null)) as mgr_later,
        max(iff(feature = 'hint_match', weight, null)) as hint_match,
        max(iff(feature = 'hint_conflict', weight, null)) as hint_conflict,
        max(iff(feature = 'null_top_exec', weight, null)) as null_top_exec,
        max(iff(feature = 'null_top_head', weight, null)) as null_top_head,
        max(iff(feature = 'null_top_other', weight, null)) as null_top_other,
        max(iff(feature = 'null_inner', weight, null)) as null_inner
    from {{ ref('manager_scoring_weights') }}
),

candidate_scores as (
    select
        f.company_id, f.person_id, f.manager_id as candidate_id, f.candidate_type,
        f.ceo_top_exec * w.ceo_top_exec
        + f.ceo_top_head * w.ceo_top_head
        + f.ceo_top_other * w.ceo_top_other
        + f.ceo_inner * w.ceo_inner
        + f.exec_top_head * w.exec_top_head
        + f.exec_top_other * w.exec_top_other
        + f.exec_inner * w.exec_inner
        + f.ceo_exec_avail * w.ceo_exec_avail
        + f.r2 * w.r2
        + f.r3 * w.r3
        + f.r4 * w.r4
        + f.r5 * w.r5
        + f.r6 * w.r6
        + f.gap1 * w.gap1
        + f.gap2 * w.gap2
        + f.gap3 * w.gap3
        + f.gap4 * w.gap4
        + f.nearest * w.nearest
        + f.nearest2 * w.nearest2
        + f.mgr_earlier * w.mgr_earlier
        + f.mgr_later * w.mgr_later
        + f.hint_match * w.hint_match
        + f.hint_conflict * w.hint_conflict as score
    from {{ ref('silver_manager_candidate_features') }} f
    cross join w
),

nobody_scores as (
    select
        k.company_id, k.person_id, cast(null as varchar) as candidate_id, 'nobody' as candidate_type,
        case
            when k.has_fn then w.null_inner
            when k.seeker_bucket = 'exec' then w.null_top_exec
            when k.seeker_bucket = 'head' then w.null_top_head
            else w.null_top_other
        end as score
    from {{ ref('silver_manager_seekers') }} k
    cross join w
),

all_scores as (
    select * from candidate_scores
    union all
    select * from nobody_scores
),

shifted as (        -- subtract the person's highest score first, so exp() cannot overflow
    select *, exp(score - max(score) over (partition by person_id)) as e
    from all_scores
)

select
    company_id, person_id, candidate_id, candidate_type, score,
    e / sum(e) over (partition by person_id) as probability
from shifted
