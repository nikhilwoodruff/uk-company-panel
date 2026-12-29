# How the panel works

We read electronic Companies House accounts, match company numbers and reporting periods, and attach register attributes from 26 December 2026. We prefer the company's own figures over group totals. Where a period lacks a tagged value we can use the comparative column of a later filing. Historical rows therefore include information published later.

Every value has a basis. `as_filed` and `next_filing` identify the two columns. `stand_in` uses a related concept such as shareholders’ funds. `calculated` uses component amounts. Balance checks support sign corrections (`sign`) and standalone accruals (`balance`, `face_accrual`). We only move accruals when placement and arithmetic support a separate line. `note` adds table readings with field-specific checks. The extra note pass covered 104 available daily archives. Sign inferences can disagree with printed brackets.

## Checks and limitations

For the original 31 measures, on 194 filings selected for field coverage, 2,609 of 2,738 reference figures matched within £1. Of 2,634 scored outputs, six had a different amount and 19 lacked support. 23 of 31 fields reached 90% recall. On 299 filings selected for gaps, 2,802 of 3,157 matched. Both samples informed development. References are model readings with mismatch reviews, without independent human validation. No model fills enter v1.0.

Long-term debtors and staff costs are particularly incomplete. Paper filings, larger businesses and early years have uneven coverage. Registered locations can be newer than the accounts.

## Eight additional measures in v1.0

Shareholders’ funds use all 354 processed batches. They can overlap with net assets. The seven income statement measures use 108 locally available source archives. They require GBP, a matching reporting period and company scope. We exclude conflicting values and check cost of sales against turnover less gross profit and tax against the difference between pre- and post-tax profit where possible. Tax expense can include deferred tax. A credit is negative. Costs are positive deductions.

The eight lack independent accuracy scores. See additional.csv for counts and manifest.json for definitions. The original 31 measures are unchanged. Changes.parquet describes earlier corrections. Review and proposal files are outside the core data.
