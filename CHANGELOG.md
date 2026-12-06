# Changelog

## 1.0.0 - 2026-12-05

Initial release.

* Zendesk SLA audit over an SLA export CSV (one row per
  ticket per metric): breached metrics with overrun in
  minutes and as a percentage of target, at-risk
  unsolved tickets inside a configurable risk window,
  tickets with no SLA coverage (blank priority or blank
  policy), repeated breaches across metrics and within
  one metric, slow first replies on Urgent tickets
  ranked worst first, stale unsolved tickets with no
  breach recorded, and bad data (negative or invalid
  minutes, breach flags contradicting the numbers,
  unknown metrics, missing targets on breached rows,
  unparseable dates, malformed rows, missing ticket
  ids).
* Summary with total tickets, rows, findings, errors,
  warnings, breached rows out of rated rows, and total
  breached minutes, plus breach-rate tables per policy,
  per priority, per metric, and per group, and a ranked
  table of the slowest Urgent first replies.
* A breach is computed from the numbers, never trusted
  from the flag alone; the flag is checked against the
  numbers separately. Exactly at target passes, one
  minute over fails, exactly at the risk threshold is
  at-risk, and exactly at the stale limit is stale.
  When a first reply row has no actual minutes but both
  timestamps parse, the first reply time is computed
  from the timestamps.
* Defensive parsing (ISO 8601 with or without a
  timezone, plus common day/month/year forms; minutes
  accept decimals and thousands commas); a bad row is
  reported as a finding and never crashes the run.
  UTF-8 BOM headers, header aliases, and extra columns
  handled.
* Findings carry a ticket id, a rule name, a severity
  (error or warning), and a message; errors and warnings
  are counted in the summary. Rows whose breach status
  cannot be measured are left out of the breach-rate
  denominators.
* Text and --json output, --out file output, --as-of,
  --risk-pct (default 25), and --stale-days (default 7)
  thresholds, and a --check CI gate that exits 1 on
  errors (and on warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
