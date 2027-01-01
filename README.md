# Texas Flood Insurance Exposure and Loss

**Question:** for flood insurance in Texas, how do paid losses compare with the premium earned, by year, county and
flood zone?

**Headline finding:** across 2015 to 2025, net paid to date is **2.481** times the earned premium proxy. Without
claims dated August and September 2017 (Hurricane Harvey period) it is **0.576**. One event window holds
$9,052,743,323 of the $11,789,094,256 paid.

The ratio is a proxy built from public data. It is not an actuarial loss ratio.

**Status:** local DuckDB pipeline, Snowflake live build and local Airflow monthly DAG are built, with claims vintage history, aggregate
snapshots, environment separation and slim CI. Power BI Project files are built and Desktop refresh is pending verification. Nothing is published.

## Data

| item | value |
|---|---|
| Source | OpenFEMA NFIP Redacted Policies v3 and Redacted Claims v3 |
| Slice | Texas. Policies with effective date 2014 onward; claims with loss date 2015 onward |
| Publish years | 2015 to 2025 |
| Raw policy rows | 8,512,447 (data as of 2026-12-12) |
| Raw claim rows | 151,282 (data as of 2026-11-16) |
| Counties | 254 (Census 2020) plus `Unknown` |

2014 is loaded so that terms running into 2015 are counted. 2026 is partial and not published.

## Architecture

Solid boxes are built. Dashed boxes are planned and do not exist.

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false, "wrappingWidth": 400}}}%%
flowchart LR
    A[OpenFEMA API v3] --> B[Raw Parquet<br/>batches, manifest<br/>and SHA-256]
    B --> C[dbt staging]
    C --> D[dbt intermediate]
    D --> E[dbt marts<br/>DuckDB]
    F[Seeds: counties,<br/>flood zones] --> C
    F --> D
    F --> E
    E --> G[Power BI<br/>PBIP model<br/>Desktop verify]
    B --> H[Snowflake<br/>live build]
    I[Airflow monthly<br/>local DAG] --> A

    classDef planned stroke-dasharray: 5 5;
    class G planned;
```

## Model layers

| layer | what it does | models |
|---|---|---|
| Staging | one row per raw row, typed, flagged, nothing removed | `stg_nfip__policies`, `stg_nfip__claims` |
| Intermediate | earned premium by year, claim loss year, vintage history, restatement history, aggregates | 8 models |
| Marts | exposure and loss by grain, with dimensions | 4 aggregates, 5 dimensions |

## Mart grains

| mart | one row per | rows |
|---|---|---|
| `agg_county_year_exposure_loss` | county and publish year (full 254 county grid) | 2,805 |
| `agg_county_zone_year_exposure_loss` | county, flood zone group and publish year | 8,021 |
| `agg_state_year_exposure_loss` | publish year | 11 |
| `agg_zone_year_exposure_loss` | flood zone group and publish year | 114 |

Dimensions: county (255 rows), raw flood zone (61), zone group (11), month (156), year (11).

## Headline metric

**Loss year paid to date loss ratio proxy:** net paid on claims whose loss date falls in a year, divided by the
premium earned in that year. Premium is spread over each policy term day by day. Payments are as of the claims data
date, so recent years can still grow. The canonical definition is in the
[metric dictionary](docs/metric_dictionary.md#headline-metric-loss-year-paid-to-date-loss-ratio-proxy).

## Key findings

All ratios are proxies, paid to date. Source: [Gate 4 report](docs/gate4_report.md).

**Harvey.** The 2017 state loss ratio proxy of 26.1 includes $9,052,743,323 net paid on claims dated August and
September 2017 (92,690 claims). Excluding those claims it is 0.046. Never read 26.1 without both figures.

**Flood zones, 2015 to 2025:**

| zone group | premium share | net paid share | loss ratio | ex Harvey |
|---|---|---|---|---|
| X (outside the special flood hazard area) | 53.6% | 51.1% | 2.368 | 0.564 |
| AE | 36.7% | 44.1% | 2.980 | 0.634 |
| VE (coastal) | 4.8% | 0.1% | 0.069 | 0.040 |

*Inference:* zone X takes about half of paid losses, so a zone label alone does not show where flood losses fall.
The data does not show why VE ratios are low.

**Suppression.** Ratios are hidden where a cell has under 50 earned unit years or under $25,000 earned premium.

| mart | suppressed rows | share of premium in them, by year |
|---|---|---|
| county x year | 1,072 (265 more rows have no data) | 0.217% to 0.433% |
| zone x year | 36 of 114 | 0.001% to 0.017% |
| county x zone x year | 4,806 of 8,021 | 0.848% to 1.641% |

Most county by zone cells are too thin to show a ratio, but they hold little premium.

## Built and planned

| item | state |
|---|---|
| Extraction with manifest, checksums and resume | built |
| dbt staging, intermediate and marts on DuckDB, with tests and contracts | built |
| CI on synthetic fixtures | built; full build on main, slim state selection on pull requests |
| Snowflake | built: raw load, dbt build, unit tests, freshness, 9 of 9 parity, vintage history and snapshots; see [Gate 6](docs/gate6_report.md) and [Gate 7](docs/gate7_report.md) reports |
| Airflow | built locally and full monthly publish run completed: extract, quarantine, candidate build, parity gate 9 of 9, prod publish marker; see [Gate 8 report](docs/gate8_report.md) |
| Power BI dashboard | PBIP and TMDL semantic model built; Desktop refresh and screenshot pending; see [Gate 9 report](docs/gate9_report.md) |

## Run it

PowerShell, from the repository root. Python 3.12.0 was used.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

dbt reads `dbt/profiles.yml`, which is not committed. Create it from the template:

```powershell
Copy-Item dbt\profiles.example.yml dbt\profiles.yml
```

On macOS or Linux, use `cp` and the `.venv/bin/` paths.

### Local CI run (no downloaded data)

```powershell
.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --target ci
```

This builds every model on the files in `dbt/fixtures/` and runs the data and unit tests. It needs committed files
only. It proves the SQL and tests run, not that the numbers are right.

```powershell
.venv\Scripts\sqlfluff lint dbt\models dbt\macros
```

```powershell
.venv\Scripts\python scripts\check_doc_links.py
```

On Windows, set `PYTHONUTF8` to 1 before you redirect `sqlfluff` output to a file or `NUL`. Without it, `sqlfluff`
can fail with `UnicodeEncodeError` and exit 1 although the lint passed.

```powershell
$env:PYTHONUTF8 = "1"
```

[The GitHub Actions workflow](.github/workflows/ci.yml) runs the same steps on push and pull request. It uses no
secrets and downloads no FEMA data.

### Precommit checks

Run sqlfluff, yamllint and basic file checks before each commit. The first run downloads the hooks.

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pre-commit install
```

```powershell
pre-commit run --all-files
```

Commit from a shell where the environment is active, so the sqlfluff hook finds dbt. `dbt/profiles.yml` must exist.

### Full data run

This needs the raw batches named in [docs/manifest.json](docs/manifest.json) under `data_raw/`. They are not in the
repository, and the scripts stop with a message that lists any missing folder. The steps run in this order:

| step | script | makes |
|---|---|---|
| 1. extract (network) | `extract_openfema.py claims`, `extract_openfema.py policies` | raw batch and manifest entry |
| 2. choose the canonical batch | `canonical_batches.py` | `canonical` in the manifest |
| 3. build and profile | `verify_generation.py` | local databases, profile files, Day 0 and Gate 1A reports |
| 4. build and check | `run_gate4.py` | dbt targets, tests, lint, reconciliation, Gate 4 report |

Steps 1 and 2 made the current batches and are not rerun to reproduce them. With those batches present, run:

```powershell
.venv\Scripts\python scripts\verify_generation.py
```

```powershell
.venv\Scripts\python scripts\run_gate4.py
```

**Limit:** a fresh clone cannot download the same batches again. OpenFEMA serves only the current data. Running on a
newer extract needs the steps in the [runbook](docs/runbook.md#monthly-extract), and some checks are pinned to the
current batches.

### Full refresh after seed column changes

A local DuckDB file keeps a seed table's old columns, and `dbt build` then fails while loading that seed. After any
seed gains, loses or renames a column, run once per target:

```powershell
.venv\Scripts\dbt build --full-refresh --project-dir dbt --profiles-dir dbt --target ci
```

```powershell
.venv\Scripts\dbt build --full-refresh --project-dir dbt --profiles-dir dbt --target dev
```

### View the dbt docs

```powershell
.venv\Scripts\dbt docs serve --project-dir dbt --profiles-dir dbt
```

## Documentation

| document | for |
|---|---|
| [Owner guide](docs/owner_guide.md) | the project explained from first principles |
| [Architecture](docs/architecture.md) | how the pipeline works |
| [Model catalog](docs/model_catalog.md) | every source, seed and model |
| [Metric dictionary](docs/metric_dictionary.md) | canonical metric definitions |
| [Decision log](docs/decision_log.md) | what was chosen and why |
| [Runbook](docs/runbook.md) | how to operate it |
| [Snowflake trial checklist](docs/snowflake_trial_checklist.md) | trial design and live checks |
| [Snowflake trial run plan](docs/snowflake_trial_plan.md) | order of work used for live build |
| [Key pair login](docs/snowflake_key_pair.md) | Snowflake service user sign in |
| [Interview walkthrough](docs/interview_walkthrough.md) | how to present it |
| [Glossary](docs/glossary.md) | terms |
| [Premium definitions](docs/premium_definitions.md) | source field wording and refund rules |

Gate reports: [Day 0](docs/day0_profile_report.md), [Gate 1A](docs/gate1a_report.md),
[Gate 2](docs/gate2_report.md), [Gate 3](docs/gate3_report.md), [Gate 4](docs/gate4_report.md),
[Gate 6](docs/gate6_report.md), [Gate 7](docs/gate7_report.md), [Gate 8](docs/gate8_report.md).

## Limits

- The loss ratio is a proxy. Earned premium is modelled from policy terms, not taken from insurer accounts.
- That cancelled premium is gross, and that premium includes ICC, are inferences, not FEMA definitions.
- There is no stable policy identifier, so overlap between rows of the same policy cannot be found or removed.
- County and zone on claims and policies come from different fields, so cell level ratios are approximate.
- The Harvey flag is a date window (August and September 2017), not a cause of loss.
- 2025 is immature and 2024 is still developing. Older years are not necessarily final.
- The state x year mart is not suppressed.
- Only one real claims vintage has been observed in Snowflake. Update and delete paths are fixture tested until a second real vintage lands. See the [Gate 7 report](docs/gate7_report.md).

## Data attribution

Data source: [OpenFEMA](https://www.fema.gov/about/reports-and-data/openfema), NFIP Redacted Policies v3 and Redacted Claims v3.
FEMA and the Federal Government cannot vouch for the data or analyses derived from it after it has been retrieved
from FEMA's website. See the [OpenFEMA terms](https://www.fema.gov/about/openfema/terms-conditions).
County names come from the U.S. Census Bureau
[2020 county code file](https://www2.census.gov/geo/docs/reference/codes2020/cou/st48_tx_cou2020.txt).
Raw FEMA extracts are not in this repository.

## License

The code is under the [MIT license](LICENSE), copyright Shreevershith Kollabettu. The license does not cover FEMA or
Census data, which keep their own terms.
