-- Self-checking query: each signal's total in SQL against the Python reference.
-- Every row should say OK. Run in Snowsight (any role that can read SILVER).
with sql_side as (
    select 'ceo_top_exec' as feature, sum(ceo_top_exec) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'ceo_top_head' as feature, sum(ceo_top_head) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'ceo_top_other' as feature, sum(ceo_top_other) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'ceo_inner' as feature, sum(ceo_inner) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'exec_top_head' as feature, sum(exec_top_head) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'exec_top_other' as feature, sum(exec_top_other) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'exec_inner' as feature, sum(exec_inner) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'ceo_exec_avail' as feature, sum(ceo_exec_avail) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'r2' as feature, sum(r2) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'r3' as feature, sum(r3) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'r4' as feature, sum(r4) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'r5' as feature, sum(r5) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'r6' as feature, sum(r6) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'gap1' as feature, sum(gap1) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'gap2' as feature, sum(gap2) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'gap3' as feature, sum(gap3) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'gap4' as feature, sum(gap4) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'nearest' as feature, sum(nearest) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'nearest2' as feature, sum(nearest2) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'mgr_earlier' as feature, sum(mgr_earlier) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'mgr_later' as feature, sum(mgr_later) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'hint_match' as feature, sum(hint_match) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'hint_conflict' as feature, sum(hint_conflict) as sql_total from ORG_CHART.SILVER.SILVER_MANAGER_CANDIDATE_FEATURES
    union all
    select 'null_top_exec',  count_if(not has_fn and seeker_bucket = 'exec')  from ORG_CHART.SILVER.SILVER_MANAGER_SEEKERS
    union all
    select 'null_top_head',  count_if(not has_fn and seeker_bucket = 'head')  from ORG_CHART.SILVER.SILVER_MANAGER_SEEKERS
    union all
    select 'null_top_other', count_if(not has_fn and seeker_bucket = 'other') from ORG_CHART.SILVER.SILVER_MANAGER_SEEKERS
    union all
    select 'null_inner',     count_if(has_fn)                                 from ORG_CHART.SILVER.SILVER_MANAGER_SEEKERS
),
expected as (
    select * from values
        ('ceo_top_exec', 1620),
        ('ceo_top_head', 3643),
        ('ceo_top_other', 4709),
        ('ceo_inner', 115594),
        ('exec_top_head', 2061),
        ('exec_top_other', 2078),
        ('exec_inner', 76105),
        ('ceo_exec_avail', 77680),
        ('r2', 46988),
        ('r3', 335068),
        ('r4', 467631),
        ('r5', 614377),
        ('r6', 513269),
        ('gap1', 1082458),
        ('gap2', 509346),
        ('gap3', 285245),
        ('gap4', 100284),
        ('nearest', 1095056),
        ('nearest2', 527376),
        ('mgr_earlier', 980707),
        ('mgr_later', 585730),
        ('hint_match', 3286),
        ('hint_conflict', 60449),
        ('null_top_exec', 1620),
        ('null_top_head', 3703),
        ('null_top_other', 4765),
        ('null_inner', 119198)
    as t(feature, expected_total)
)
select
    e.feature,
    s.sql_total,
    e.expected_total,
    iff(s.sql_total = e.expected_total, 'OK', 'DIFFERENT') as status
from expected e
left join sql_side s on s.feature = e.feature
order by status desc, e.feature;
