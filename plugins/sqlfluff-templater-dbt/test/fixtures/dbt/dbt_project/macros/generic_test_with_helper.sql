{% macro is_blank(column_name) %}
    {{ column_name }} is null or {{ column_name }} = ''
{% endmacro %}

{% test not_blank(model, column_name) %}

    select  1
    from {{ model }}
    where {{ is_blank(column_name) }}

{% endtest %}
