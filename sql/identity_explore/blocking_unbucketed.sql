/*
 * Identity Explore — Block actions distribution WITHOUT buckets (SOTA, bias-free).
 * 0 BAR: Base cohort = accounts with AT LEAST ONE identity_action_blocked in last 365 days.
 *       0 bar = from base, accounts with EXACTLY 0 block actions in last 30 days.
 * Output: block_actions_count (0, 1, 2, ... 50+), account_count, user_count.
 * Constraints: is_riskified_user = false. NO product_section filter (block events use different section).
 */
with params as (
    select
        dateadd(day, -365, current_date()) as past_year_start,
        current_date() as past_year_end,
        dateadd(day, -30, current_date()) as last_30_start,
        current_date() as last_30_end
),

-- Base cohort: accounts with at least one identity_action_blocked in last 365 days
base_cohort as (
    select distinct a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_blocked'
      and p."TIMESTAMP" >= (select past_year_start from params)
      and p."TIMESTAMP" <= (select past_year_end from params)
),

base_accounts as (select distinct account_id from base_cohort),
base_users as (select distinct user_id from base_cohort),

-- Accounts/users that blocked in last 30 days
last_30_blockers as (
    select distinct a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_blocked'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
),

-- 0 bar: base cohort minus those who blocked in last 30d
zero_bar_accounts as (
    select b.account_id from base_accounts b
    left join (select distinct account_id from last_30_blockers) l on l.account_id = b.account_id
    where l.account_id is null
),
zero_bar_users as (
    select b.user_id from base_users b
    left join (select distinct user_id from last_30_blockers) l on l.user_id = b.user_id
    where l.user_id is null
),

blocking_events_30d as (
    select a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_blocked'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
),

per_account_30d as (select account_id, count(*) as block_actions_count from blocking_events_30d group by account_id),
per_user_30d as (select user_id, count(*) as block_actions_count from blocking_events_30d group by user_id),

account_with_count as (
    select 0 as block_actions_count from zero_bar_accounts
    union all
    select coalesce(p.block_actions_count, 0)
    from base_accounts b
    join (select distinct account_id from last_30_blockers) l on l.account_id = b.account_id
    left join per_account_30d p on p.account_id = b.account_id
),
user_with_count as (
    select 0 as block_actions_count from zero_bar_users
    union all
    select coalesce(p.block_actions_count, 0)
    from base_users b
    join (select distinct user_id from last_30_blockers) l on l.user_id = b.user_id
    left join per_user_30d p on p.user_id = b.user_id
),

account_capped as (select case when block_actions_count <= 49 then block_actions_count else 50 end as x_val from account_with_count),
user_capped as (select case when block_actions_count <= 49 then block_actions_count else 50 end as x_val from user_with_count),

account_counts as (select x_val, count(*) as account_count from account_capped group by x_val),
user_counts as (select x_val, count(*) as user_count from user_capped group by x_val),

all_vals as (select seq4() as x_val from table(generator(rowcount => 51)) where x_val <= 50),

final as (
    select
        a.x_val,
        case when a.x_val = 50 then '50+' else cast(a.x_val as varchar) end as block_actions_count,
        coalesce(ac.account_count, 0) as account_count,
        coalesce(uc.user_count, 0) as user_count
    from all_vals a
    left join account_counts ac on ac.x_val = a.x_val
    left join user_counts uc on uc.x_val = a.x_val
)
select block_actions_count, account_count, user_count from final order by x_val;
