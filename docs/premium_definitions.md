# Premium, cancellation and termination: official definitions

## Data dictionary (OpenFEMA, `NfipPolicies` v3)

Source: https://www.fema.gov/openfema-data-page/nfip-redacted-policies-v3 and
`https://www.fema.gov/api/open/v1/OpenFemaDataSetFields` (saved in `openfema_field_dictionary.csv`).

| field | definition (verbatim) |
|---|---|
| `totalInsurancePremiumOfThePolicy` | "Total Insurance Premium of the Policy in whole dollars. Negative values indicate a refund." |
| `cancellationDateOfFloodPolicy` | "The cancellation date of the flood policy (if any); date the flood policy goes out of force." |
| `policyTerminationDate` | "Date upon which the cancellation of a flood insurance policy becomes effective - either because it was cancelled or lapsed. When time is not specified in the field, it will default to T00:00:00.000Z" |

The dictionary does **not** say whether premium on a cancelled row is before or after the refund.
The `policyTerminationDate` wording, and the FAQ (https://www.fema.gov/about/openfema/faq), suggest it
holds the cancellation date. In the Texas extract it usually holds the scheduled end of term.

## Refund rules (NFIP Flood Insurance Manual, chapter 6 "How to Cancel", April 2021)

Source: https://www.fema.gov/sites/default/files/documents/fema_fim-6-how-to-cancel_apr2021.pdf
(reason code tables, pages 6-3 to 6-18; summary table, page 6-19). Read 2026-12-31.

| reason codes | premium refund |
|---|---|
| 05, 06, 07, 13, 19, 20, 22, 24, 25, 26 | full (05: no refund if the insured paid the insurer directly; 06: netted against paid claims) |
| 01, 02, 03, 08, 09, 10, 12, 15, 18 | pro rata (01, 02, 10, 12, 15, 18 also give full refunds for later or renewal terms) |
| 04 | full or pro rata; none for group policies |
| 21, 23 | none |

Limits of this source: one edition only. Other editions may differ, and the data holds codes
(for example 28, 45, 50, 52, 60) that this edition does not list.
