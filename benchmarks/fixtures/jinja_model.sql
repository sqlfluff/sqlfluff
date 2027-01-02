{#- A dbt-style model: variables, loops, conditionals and builtin macros. -#}
{% set payment_methods = ["credit_card", "coupon", "bank_transfer", "gift_card"] %}
{% set statuses = ["placed", "shipped", "completed", "returned"] %}

with orders as (
    select * from {{ ref("stg_orders") }}
),

payments as (
    select * from {{ ref("stg_payments") }}
),

order_payments as (
    select
        order_id,
        {% for payment_method in payment_methods %}
        sum(case when payment_method = '{{ payment_method }}' then amount else 0 end) as {{ payment_method }}_amount,
        {% endfor %}
        sum(amount) as total_amount
    from payments
    group by order_id
),

final as (
    select
        orders.order_id,
        orders.customer_id,
        orders.order_date,
        {% for status in statuses %}
        orders.status = '{{ status }}' as is_{{ status }},
        {% endfor %}
        {% for payment_method in payment_methods %}
        order_payments.{{ payment_method }}_amount,
        {% endfor %}
        order_payments.total_amount as amount
    from orders
    left join order_payments
        on orders.order_id = order_payments.order_id
    {% if var("only_recent", false) %}
    where orders.order_date > current_date - 30
    {% endif %}
)

select * from final
