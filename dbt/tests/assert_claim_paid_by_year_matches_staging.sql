with staged as (

    select
        cast(extract(year from loss_date) as integer) as loss_year,
        count(*) as claims,
        sum(total_net_paid_usd) as paid
    from {{ ref('stg_nfip__claims') }}
    group by 1

),

{% for name, model_name, counter in [('claim_rows', 'int_claim_loss_year', 'count(*)'), ('loss_cells', 'int_loss_county_zone_year', 'sum(claim_count)')] %}
    {{ name }} as (

        select
            loss_year,
            {{ counter }} as claims,
            sum(total_net_paid_incl_icc_usd) as paid
        from {{ ref(model_name) }}
        group by loss_year

    ){% if not loop.last %},{% endif %}
{% endfor %}

select
    s.loss_year,
    s.paid as staged_paid,
    r.paid as claim_row_paid,
    a.paid as loss_cell_paid
from staged as s
full outer join claim_rows as r
    on s.loss_year = r.loss_year
full outer join loss_cells as a
    on s.loss_year = a.loss_year
where
    coalesce(s.paid != r.paid or s.paid != a.paid, true)
    or coalesce(s.claims != r.claims or s.claims != a.claims, true)
