-- A typical analytics model: several CTEs, joins, aggregates, window
-- functions and CASE expressions. Some lines break the default rules
-- (capitalisation, aliasing, spacing, line length) on purpose, so that
-- linting reports violations and fixing has work to do.
with customers as (
    select
        id as customer_id,
        first_name,
        last_name,
        email,
        created_at,
        coalesce(country_code, 'unknown') as country_code
    from raw.customers
    where deleted_at is null
),

orders as (
    SELECT
        o.id as order_id,
        o.customer_id,
        o.ordered_at,
        o.status,
        o.amount_cents / 100.0 AS amount,
        row_number() over (partition by o.customer_id order by o.ordered_at) as order_seq
    FROM raw.orders o
    WHERE o.status != 'cancelled'
),

payments as (
    select
        order_id,
        sum(case when method = 'credit_card' then amount else 0 end) as credit_card_amount,
        sum(case when method = 'coupon' then amount else 0 end) as coupon_amount,
        sum(case when method = 'bank_transfer' then amount else 0 end) as bank_transfer_amount,
        sum(amount) as total_amount
    from raw.payments
    where status='success'
    group by order_id
),

customer_orders as (
    select
        customers.customer_id,
        min(orders.ordered_at) as first_order_at,
        max(orders.ordered_at) as most_recent_order_at,
        count(orders.order_id) as number_of_orders,
        sum(payments.total_amount) as lifetime_value,
        avg(payments.total_amount) as average_order_value
    from customers
    left join orders on customers.customer_id = orders.customer_id
    left join payments on orders.order_id = payments.order_id
    group by 1
)

select
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.country_code,
    co.first_order_at,
    co.most_recent_order_at,
    coalesce(co.number_of_orders, 0) as number_of_orders,
    coalesce(co.lifetime_value, 0) as lifetime_value,
    co.average_order_value,
    case
        when co.number_of_orders is null then 'prospect'
        when co.number_of_orders = 1 then 'new'
        when co.lifetime_value > 1000 and co.number_of_orders > 10 then 'vip'
        else 'returning'
    end as customer_segment,
    datediff(day, c.created_at, co.first_order_at) as days_to_first_order
from customers c
left join customer_orders co
    on c.customer_id = co.customer_id
where c.country_code in ('GB', 'US', 'FR', 'DE')
    and (co.lifetime_value is null or co.lifetime_value >= 0)
order by lifetime_value desc, c.customer_id
