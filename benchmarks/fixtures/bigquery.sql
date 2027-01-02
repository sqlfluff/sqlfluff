-- BigQuery: STRUCT, ARRAY, UNNEST, QUALIFY and backtick-quoted names.
with sessions as (
    select
        user_pseudo_id,
        event_timestamp,
        (select value.int_value from unnest(event_params) where key = 'ga_session_id') as session_id,
        struct(device.category as category, device.operating_system as os) as device,
        array_agg(struct(event_name, event_timestamp) order by event_timestamp limit 50) as events
    from `analytics-project.analytics_123456.events_*`
    where _table_suffix between format_date('%Y%m%d', date_sub(current_date(), interval 7 day))
        and format_date('%Y%m%d', current_date())
    group by 1, 2, 3, 4
)

select
    user_pseudo_id,
    session_id,
    device.category,
    array_length(events) as number_of_events,
    safe_divide(countif(e.event_name = 'purchase'), count(*)) as purchase_rate
from sessions, unnest(events) as e
group by 1, 2, 3, 4
qualify row_number() over (partition by user_pseudo_id order by number_of_events desc) = 1
