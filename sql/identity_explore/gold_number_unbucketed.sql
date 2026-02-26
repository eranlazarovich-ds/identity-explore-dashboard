/*
 * Identity Explore — Gold number WITHOUT buckets (bias-free): % with block by raw page-view count.
 * One row per integer page_views_count 0, 1, 2, ... 49, 50+. No pre-chosen buckets so the
 * activation threshold (where % with block jumps/plateaus) is data-driven.
 * Source: CONTROL_CENTER_V2_PRODUCTION, DWH join. 30-day lookback. Excludes Riskified users.
 * Output: page_views_count, account_count, accounts_with_at_least_one_block, pct_accounts_with_block.
 */
with params as (
    select 30 as lookback_days
),

page_views_per_account as (
    select
        a.account_id,
        count(*) as page_views_30d
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and lower(p.product_section) = 'identity explore'
      and p.name = 'manual_page_viewed'
      and p."TIMESTAMP" >= dateadd(day, -(select lookback_days from params), current_date())
    group by a.account_id
),

block_actions_per_account as (
    select
        a.account_id,
        count(*) as block_actions_30d
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_blocked'
      and p."TIMESTAMP" >= dateadd(day, -(select lookback_days from params), current_date())
    group by a.account_id
),

combined as (
    select
        pv.account_id,
        pv.page_views_30d,
        coalesce(bl.block_actions_30d, 0) as block_actions_30d
    from page_views_per_account pv
    left join block_actions_per_account bl on bl.account_id = pv.account_id
),

capped as (
    select
        case when page_views_30d <= 49 then page_views_30d else 50 end as x_val,
        case when page_views_30d <= 49 then cast(page_views_30d as varchar) else '50+' end as page_views_count,
        case when block_actions_30d >= 1 then 1 else 0 end as has_block
    from combined
),

by_count as (
    select
        x_val,
        max(page_views_count) as page_views_count,
        count(*) as account_count,
        sum(has_block) as accounts_with_at_least_one_block
    from capped
    group by x_val
),

all_vals as (
    select seq4() as x_val from table(generator(rowcount => 51)) where x_val <= 50
),

final as (
    select
        coalesce(a.x_val, b.x_val) as x_val,
        coalesce(b.page_views_count, cast(a.x_val as varchar)) as page_views_count,
        coalesce(b.account_count, 0) as account_count,
        coalesce(b.accounts_with_at_least_one_block, 0) as accounts_with_at_least_one_block,
        case when coalesce(b.account_count, 0) = 0 then null
             else round(100.0 * b.accounts_with_at_least_one_block / b.account_count, 2) end as pct_accounts_with_block
    from all_vals a
    left join by_count b on b.x_val = a.x_val
    where a.x_val <= 50
)

select
    page_views_count,
    account_count,
    accounts_with_at_least_one_block,
    pct_accounts_with_block
from final
order by x_val;
