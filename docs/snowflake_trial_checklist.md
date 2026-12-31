# Snowflake trial checklist

**Everything in this document is PLANNED. No Snowflake account or trial exists, and nothing has run on Snowflake.** Starting the trial needs explicit approval, because the 30 day clock starts at sign up.

## 1. Trial facts (official pages, accessed 2026-12-30)

| item | what the page says | source |
|---|---|---|
| length | 30 days from sign up, or until the free balance is used up, whichever comes first | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| credit limit | $400 of free usage; compute, storage and serverless features all draw on it | [Sign up page](https://signup.snowflake.com/), [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| payment | an email address is enough; no payment information is required | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| edition | cloud, region and edition are chosen at sign up; the form showed Enterprise and US East (Ohio) by default | [Sign up page](https://signup.snowflake.com/) |
| editions that exist | Standard, Enterprise, Business Critical, Virtual Private Snowflake. Which of these the form offers was not checked | [Editions](https://docs.snowflake.com/en/user-guide/intro-editions) |
| Cortex and other AI features | disabled by default on self-service trial accounts until a credit card is added | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| Cortex regions | model availability differs by region | [Regional availability](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql-regional-availability) |
| not available on trials | external network access, hybrid tables, outbound private connectivity, Openflow, Duo MFA | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| at the end | the account is suspended; unused balance expires | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |
| cancelling | only through Snowflake Support, not the web interface | [Trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account) |

Recommendation (PLANNED): Standard Edition, because nothing in this design needs an Enterprise feature; an AWS US region;
no credit card, so no Cortex. The project has no AI step.

## 2. Design (PLANNED)

| topic | where it lives |
|---|---|
| database `TEXAS_FLOOD`, schemas, `TF_` roles and warehouses, grants, query tags, resource monitor | [`sql_snowflake/00_bootstrap.sql`](../sql_snowflake/00_bootstrap.sql) |
| key pair login for the service user `TF_DBT_SVC` | [Key pair login](snowflake_key_pair.md) |
| raw load by batch id, with checks | [`scripts/load_snowflake.py`](../scripts/load_snowflake.py) |
| dbt target and adapter pins | `dbt/profiles.example.yml`, `requirements-snowflake.txt` |
| parity of the nine marts and dimensions | [`scripts/parity_check.py`](../scripts/parity_check.py) |
| order of work | [Trial run plan](snowflake_trial_plan.md) |

Adapter check on 2026-12-31: `dbt-snowflake==1.12.6` installs with `dbt-core==1.12.8` and
`snowflake-connector-python==5.4.0`, and `pip check` reports no broken requirements. `dbt parse` and
`dbt compile --no-introspect --no-populate-cache` pass for the Snowflake target without an account. A normal
`dbt compile` needs a login.

References: [PUT](https://docs.snowflake.com/en/sql-reference/sql/put),
[COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table),
[resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors),
[key pair authentication](https://docs.snowflake.com/en/user-guide/key-pair-auth).
