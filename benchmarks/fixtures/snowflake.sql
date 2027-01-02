-- Snowflake: semi-structured data, FLATTEN, QUALIFY and MERGE.
create or replace transient table analytics.events_flat as
select
    e.id,
    e.payload:user.id::varchar as user_id,
    e.payload:event_type::varchar as event_type,
    f.value:sku::varchar as sku,
    f.value:quantity::number(10, 0) as quantity,
    try_to_timestamp_ntz(e.payload:ts::varchar) as event_ts
from raw.events as e,
    lateral flatten(input => e.payload:items, outer => true) as f
where e.loaded_at >= dateadd(day, -3, current_timestamp())
qualify row_number() over (partition by e.id, f.index order by e.loaded_at desc) = 1;

merge into analytics.inventory as tgt
using (
    select sku, sum(quantity) as quantity
    from analytics.events_flat
    where event_type = 'purchase'
    group by sku
) as src
    on tgt.sku = src.sku
when matched then update set tgt.quantity = tgt.quantity - src.quantity
when not matched then insert (sku, quantity) values (src.sku, -src.quantity);
