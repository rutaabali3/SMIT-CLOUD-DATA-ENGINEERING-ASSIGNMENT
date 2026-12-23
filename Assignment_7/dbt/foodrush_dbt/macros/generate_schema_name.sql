{#- Use the schema names from dbt_project.yml as they are (FOODRUSH_STAGING, FOODRUSH_MARTS),
    instead of dbt's default <target schema>_<custom schema>. In CI, prefix them with CI_. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set name = (custom_schema_name or target.schema) | trim | upper -%}
    {{ 'CI_' ~ name if target.name == 'ci' else name }}
{%- endmacro %}
