{#
Date boundary convention, used by staging and intermediate models:
  - effective date is inclusive (first day in force)
  - termination date is exclusive (first day no longer in force)
  - cancellation date is exclusive (first day no longer in force)
  - scheduled term days = termination date - effective date
  - actual in force end = the earlier of termination and cancellation (when there is one), never before effective
A term with a missing date or termination on or before effective is invalid: it earns nothing and stays flagged.
#}
{% macro in_force_end(effective_date, termination_date, cancellation_date) -%}
    {{ greatest_non_null(
        least_non_null('coalesce(' ~ cancellation_date ~ ', ' ~ termination_date ~ ')', termination_date),
        effective_date
    ) }}
{%- endmacro %}
