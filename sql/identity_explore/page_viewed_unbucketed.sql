/*
 * Identity Explore — Page views distribution WITHOUT buckets (bias-free trend).
 * 0 BAR: Base cohort = accounts with AT LEAST ONE IE event (view OR block) in last 365 days.
 *       0 bar = from base, accounts with EXACTLY 0 page views in last 30 days.
 * Output: page_views_count (0, 1, 2, ... 50+), account_count.
 * Constraints: is_riskified_user = false, product_section = 'identity explore'.
 */
with params as (
    select
        dateadd(day, -365, current_date()) as past_year_start,
        current_date() as past_year_end,
        dateadd(day, -30, current_date()) as last_30_start,
        current_date() as last_30_end
),

-- Base cohort: accounts with at least one IE event (view OR block) in last 365 days
base_cohort as (
    select distinct a.account_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and lower(p.product_section) = 'identity explore'
      and (p.name = 'manual_page_viewed' or p.name = 'identity_action_blocked')
      and p."TIMESTAMP" >= (select past_year_start from params)
      and p."TIMESTAMP" <= (select past_year_end from params)
),

-- Accounts that viewed IE page in last 30 days
last_30_viewers as (
    select distinct a.account_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and lower(p.product_section) = 'identity explore'
      and p.name = 'manual_page_viewed'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
),

-- 0 bar: base cohort minus those who viewed in last 30d (exactly 0 page views)
zero_bar as (
    select b.account_id
    from base_cohort b
    left join last_30_viewers l on l.account_id = b.account_id
    where l.account_id is null
),

page_views_30d as (
    select a.account_id, count(*) as page_views_count
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and lower(p.product_section) = 'identity explore'
      and p.name = 'manual_page_viewed'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
    group by a.account_id
),

account_with_count as (
    select 0 as page_views_count from zero_bar
    union all
    select p.page_views_count from base_cohort b
    join page_views_30d p on p.account_id = b.account_id
),

capped as (
    select
        case when page_views_count <= 49 then page_views_count else 50 end as x_val,
        case when page_views_count <= 49 then cast(page_views_count as varchar) else '50+' end as page_views_count_label
    from account_with_count
),

counts as (
    select x_val, max(page_views_count_label) as page_views_count_label, count(*) as account_count
    from capped group by x_val
),

all_vals as (select seq4() as x_val from table(generator(rowcount => 51)) where x_val <= 50),

final as (
    select
        a.x_val,
        coalesce(c.page_views_count_label, case when a.x_val = 50 then '50+' else cast(a.x_val as varchar) end) as page_views_count,
        coalesce(c.account_count, 0) as account_count
    from all_vals a left join counts c on c.x_val = a.x_val
)
select page_views_count, account_count from final order by x_val;
