# Glossary

Plain words. Exact rules are in the [metric dictionary](metric_dictionary.md).

| term | meaning |
|---|---|
| NFIP | National Flood Insurance Program, the U.S. government flood insurance programme run by FEMA |
| Flood zone | a code for how exposed a property's location is to flooding, taken here from the zone used to rate the policy |
| Special flood hazard area | zones with higher flood risk on FEMA maps; here A, AE, AH, AO, A99, AR, V and VE |
| Earned premium | the part of a premium that belongs to the days already covered |
| Loss ratio | losses divided by earned premium. In this project it is a proxy: paid to date, on modelled premium |
| ICC | Increased Cost of Compliance: cover that helps pay to bring a damaged building up to current flood rules |
| `policyCount` | the number of insured units on a policy row. One condominium association policy can cover many units |
| Earned unit years | units multiplied by the fraction of the year they were covered. One unit for half a year is 0.5 |
| Vintage | which version of the data you have, identified here by the newest `asOfDate` |
| `asOfDate` | the date a record was created or last updated in FEMA's source system |
| Grain | what one row of a table stands for |
| Contract | a declared list of a table's columns and types that the build enforces |
| Suppression | hiding a ratio because too little exposure or premium is behind it. The amounts stay |
| Immaturity | a recent loss year whose payments are still coming in, so its figure will likely change |
