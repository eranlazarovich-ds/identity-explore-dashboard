/*
 * Identity Explore — Unblock actions distribution WITHOUT buckets (SOTA, bias-free).
 * 0 BAR (CHURNED): Accounts that unblocked in last year MINUS those who unblocked in last 30 days.
 *
 * Logic: Count accounts who performed identity_action_unblocked in last 365d. Subtract those who unblocked in last 30d.
 *        The remainder = churned (unblocked before, not in last 30d).
 *
 * Output: unblock_actions_count (0, 1, 2, ... 50+), account_count, user_count.
 * Constraints: is_riskified_user = false. NO product_section filter (unblock events use different section).
 */
with params as (
    select
        dateadd(day, -365, current_date()) as past_year_start,
        current_date() as past_year_end,
        dateadd(day, -30, current_date()) as last_30_start,
        current_date() as last_30_end
),

-- Accounts/users that unblocked in last year (365 days)
past_year_unblockers as (
    select distinct a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_unblocked'
      and p."TIMESTAMP" >= (select past_year_start from params)
      and p."TIMESTAMP" <= (select past_year_end from params)
),

-- Accounts/users that unblocked in last 30 days
last_30_days_unblockers as (
    select distinct a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_unblocked'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
),

base_accounts as (select distinct account_id from past_year_unblockers),
base_users as (select distinct user_id from past_year_unblockers),

-- 0 bar = CHURNED: unblocked in last year but NOT in last 30 days
churned_accounts as (
    select b.account_id from base_accounts b
    left join (select distinct account_id from last_30_days_unblockers) l on l.account_id = b.account_id
    where l.account_id is null
),
churned_users as (
    select b.user_id from base_users b
    left join (select distinct user_id from last_30_days_unblockers) l on l.user_id = b.user_id
    where l.user_id is null
),

-- Unblock counts in last 30 days (for bars 1, 2, 3, ...)
unblock_events_30d as (
    select a.account_id, p.user_id
    from DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION p
    join dw.analytics.DWH_MERCHANT_DETAILS mr on p.merchant_id = mr.merchant_id
    join dw.analytics.DWH_ACCOUNT_DETAILS a on a.account_id = mr.account_id
    where p.is_riskified_user = false
      and p.name = 'identity_action_unblocked'
      and p."TIMESTAMP" >= (select last_30_start from params)
      and p."TIMESTAMP" <= (select last_30_end from params)
),

per_account_30d as (select account_id, count(*) as unblock_actions_count from unblock_events_30d group by account_id),
per_user_30d as (select user_id, count(*) as unblock_actions_count from unblock_events_30d group by user_id),

account_with_count as (
    select 0 as unblock_actions_count from churned_accounts
    union all
    select coalesce(p.unblock_actions_count, 0)
    from base_accounts b
    join (select distinct account_id from last_30_days_unblockers) l on l.account_id = b.account_id
    left join per_account_30d p on p.account_id = b.account_id
),
user_with_count as (
    select 0 as unblock_actions_count from churned_users
    union all
    select coalesce(p.unblock_actions_count, 0)
    from base_users b
    join (select distinct user_id from last_30_days_unblockers) l on l.user_id = b.user_id
    left join per_user_30d p on p.user_id = b.user_id
),

account_capped as (select case when unblock_actions_count <= 49 then unblock_actions_count else 50 end as x_val from account_with_count),
user_capped as (select case when unblock_actions_count <= 49 then unblock_actions_count else 50 end as x_val from user_with_count),

account_counts as (select x_val, count(*) as account_count from account_capped group by x_val),
user_counts as (select x_val, count(*) as user_count from user_capped group by x_val),

all_vals as (select seq4() as x_val from table(generator(rowcount => 51)) where x_val <= 50),

final as (
    select
        a.x_val,
        case when a.x_val = 50 then '50+' else cast(a.x_val as varchar) end as unblock_actions_count,
        coalesce(ac.account_count, 0) as account_count,
        coalesce(uc.user_count, 0) as user_count
    from all_vals a
    left join account_counts ac on ac.x_val = a.x_val
    left join user_counts uc on uc.x_val = a.x_val
)
select unblock_actions_count, account_count, user_count from final order by x_val;
