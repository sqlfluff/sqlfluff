{% if flags.FULL_REFRESH %}
select 1 as full_refresh
{% else %}
select 0 as incremental
{% endif %}
