# Texas Flood Insurance Exposure and Loss

**Status: in progress. Gate 4 (dbt mart models) is built and runs locally. Nothing is published.**

Portfolio project on OpenFEMA NFIP redacted policies and claims for Texas.

| stage | status |
|---|---|
| Local extraction and DuckDB profiling (Day 0, Gate 1A) | built |
| Metric rules (`docs/metric_dictionary.md`) | locked for earned premium, ICC and suppression |
| dbt staging: `stg_nfip__policies`, `stg_nfip__claims` | built, DuckDB only |
| dbt intermediate: `int_policy_year_exposure`, `int_claim_loss_year`, two county-zone-year aggregates | built, DuckDB only |
| Flood zone grouping and risk band | approved; intermediate models keep the raw rated zone beside them |
| Marts: county, county x zone, state and zone by year; county, flood zone, zone group, date and year dimensions | built, DuckDB only |
| Snowflake | **not built**: placeholder target, no account, no credentials |
| Airflow | **not built** |
| Power BI | **not built** (planned use declared as a dbt exposure) |

## Run (PowerShell, from the repository root)

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

**Full refresh after seed column changes.** A local DuckDB file keeps a seed table's old columns, and `dbt build`
then fails while loading that seed. After any seed gains, loses or renames a column, run once per target:

    .venv\Scripts\dbt build --full-refresh --project-dir dbt --profiles-dir dbt --target ci
    .venv\Scripts\dbt build --full-refresh --project-dir dbt --profiles-dir dbt --target dev

dbt models on the synthetic fixtures (needs no downloaded data):

    .venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --target ci

Everything for Gate 2 on the real batches: build, docs, lint, reconciliation and report
(needs `data_raw/`):

    .venv\Scripts\python scripts\run_gate2.py

Everything for Gate 3 (staging and intermediate on both targets, tests, docs, lint, both reconciliations, report).
Needs `data_raw/`, including the Gate 1A database `data_raw/gate1a.duckdb`:

    .venv\Scripts\python scripts\run_gate3.py

Everything for Gate 4 (all models on both targets, tests, docs, lint, three reconciliations, report).
Needs `data_raw/`, including `data_raw/gate1a.duckdb`:

    .venv\Scripts\python scripts\run_gate4.py

View the dbt docs after that:

    .venv\Scripts\dbt docs serve --project-dir dbt --profiles-dir dbt

Extract a new claims batch (the API can return 503, then use `--resume RUN_ID`):

    .venv\Scripts\python scripts\extract_openfema.py claims
    .venv\Scripts\python scripts\canonical_batches.py

Regenerate the Day 0 and Gate 1A reports and profile CSVs twice and compare hashes:

    .venv\Scripts\python scripts\verify_generation.py

Checks:

    .venv\Scripts\python tests\test_day0.py
    .venv\Scripts\python tests\test_gate1a.py
    .venv\Scripts\sqlfluff lint dbt\models dbt\macros

## Where to look

- Gate 4 report: `docs/gate4_report.md`
- Gate 3 report: `docs/gate3_report.md`
- Gate 2 report: `docs/gate2_report.md`
- Gate 1A report: `docs/gate1a_report.md`
- Day 0 report: `docs/day0_profile_report.md`
- Metric dictionary: `docs/metric_dictionary.md`
- Batches and the canonical choice: `docs/manifest.json` (Day 0 batch detail: `docs/day0_manifest.json`)

## Limits

- The loss ratio is a proxy, not an actuarial loss ratio. Earned premium is modelled from policy terms.
- That cancelled premium is gross, and that premium includes ICC, are inferred, not FEMA definitions.
- There is no stable policy identifier, so transaction overlap between rows cannot be proven.
- Exposure is per policy row. Overlap between rows of the same policy cannot be detected or removed.
- Insured units active counts a renewal within a year twice; it is not the suppression count.
- County and zone on claims and policies come from different fields, so cell-level joins are approximate.
- The Harvey flag is a date window (August and September 2017), not a cause of loss.
- Only the county-year mart has zero rows for counties without data; zone marts hold keys with data.
- The state-year mart is not suppressed.
- The 2017 loss ratio is a Harvey outlier; read it with the ex Harvey figure (`docs/metric_dictionary.md`).
- 2025 is immature and 2024 developing paid to date. Unflagged years are not necessarily final.
- The raw data is not in the repository. The `ci` target only proves the SQL runs.
- Nothing has been tested on Snowflake; some staging SQL is DuckDB-specific.

Data source: OpenFEMA. FEMA and the Federal Government cannot vouch for the data
or analyses derived from it after it has been retrieved from FEMA's website.
