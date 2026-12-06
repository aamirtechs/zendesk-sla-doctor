# zendesk-sla-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/zendesk-sla-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/zendesk-sla-doctor/issues)

A zero-dependency Python CLI that audits a Zendesk SLA
export CSV (one row per ticket per SLA metric) and flags
every ticket that breached, is about to breach, or was
never covered by an SLA policy at all. Zendesk measures
up to seven SLA metrics per ticket (first reply time,
next reply time, periodic update time, requester wait
time, agent work time, total resolution time, plus
ownership time for group SLAs), and it records breaches
reliably but cannot notify anyone when one happens.
Triggers cannot be built on SLA breach status at all,
so the only supported escalation is a time-based
automation that fires about an hour either side of the
deadline. This tool turns a raw export into a breach
list, a per-policy and per-priority breach-rate table,
and an at-risk watchlist, so a support lead can see the
damage and the near misses without paying for a
dashboard product.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install zendesk-sla-doctor
```

Or run it straight from the source checkout:

```bash
python3 zendesk_sla_doctor.py examples/sample.csv --as-of 2026-12-05
```

## Input format

A CSV export with a header row, one row per ticket per
SLA metric. Columns used: `ticket_id`, `sla_policy`,
`metric`, `priority`, `target_minutes`,
`actual_minutes`, `breach`, `created_at`,
`first_reply_at`, `solved_at`, `status`, `group`, and
`assignee`. Extra columns are ignored, so a full SLA
export works as-is. A UTF-8 BOM header is handled. Only
`ticket_id` and `metric` are required; the checks that
need a missing column are skipped.

`ticket_id` also accepts `ticket` or `id`;
`sla_policy` also accepts `policy` or `sla`; `metric`
also accepts `sla_metric`; `target_minutes` also
accepts `target`; `actual_minutes` also accepts
`actual`; `breach` also accepts `breached`; `created_at`
also accepts `created`; `first_reply_at` also accepts
`first_reply`; `solved_at` also accepts `solved`;
`status` also accepts `state`; `assignee` also accepts
`agent`.

The `metric` column holds one of the seven Zendesk SLA
metrics: `first_reply`, `next_reply`,
`periodic_update`, `requester_wait`, `agent_work`,
`total_resolution`, or `ownership`. The `priority`
column holds `Low`, `Normal`, `High`, or `Urgent`. The
`breach` column holds `yes` or `no` (also `true` /
`false`, `y` / `n`, `1` / `0`). The `status` column
holds values like `open`, `pending`, `hold`, `new`,
`solved`, or `closed`; a ticket counts as solved when
any of its rows has a solved status or a `solved_at`
date.

```csv
ticket_id,sla_policy,metric,priority,target_minutes,actual_minutes,breach,created_at,first_reply_at,solved_at,status,group,assignee
T-1001,Standard Support,first_reply,Urgent,30,75,yes,2026-11-28T09:00:00,2026-11-28T10:15:00,2026-11-28T12:00:00,solved,Technical,Ana Ruiz
T-1001,Standard Support,total_resolution,Urgent,480,600,yes,2026-11-28T09:00:00,2026-11-28T10:15:00,2026-11-28T12:00:00,solved,Technical,Ana Ruiz
T-1002,Premium Support,first_reply,High,60,55,no,2026-11-30T08:00:00,2026-11-30T08:55:00,2026-11-30T10:00:00,solved,Billing,Ben Ortiz
```

Dates accept ISO 8601 with or without a timezone
(`2026-11-28`, `2026-11-28T09:00:00Z`), plus
day/month/year and month/day/year forms. A date with no
timezone is read as UTC. Minutes accept whole numbers
and decimals, with optional thousands commas.

## What it checks

Errors, the ones that mean a breach, missing coverage,
or bad data:

* `sla-breach`: actual minutes over target minutes on a
  metric, with the overrun in minutes and as a
  percentage of target. A breach is computed from the
  numbers, never trusted from the flag alone.
* `no-sla-coverage`: the priority is blank (Zendesk
  applies no SLA when priority is blank) or the SLA
  policy is blank, so no policy covered the ticket.
* `repeated-breach`: the same ticket breached two or
  more metrics.
* `repeated-metric-breach`: the same metric breached
  twice or more on one ticket (next reply and periodic
  update can breach repeatedly).
* `breach-flag-mismatch`: the breach flag contradicts
  the numbers, flag yes with actual at or under target,
  flag no with actual over target, or flag yes with no
  actual minutes recorded at all.
* `negative-minutes`: a negative target or actual
  minutes value.
* `invalid-minutes`: a target or actual value that is
  not a number.
* `unknown-metric`: a metric name that is not one of
  the seven Zendesk SLA metrics. Breach checks are
  skipped for that row, because the metric cannot be
  classified.
* `missing-target`: a breached row (breach flag yes)
  with a blank target, so the breach cannot be measured.
* `invalid-timestamp`: a created, first reply, or
  solved date that matches no known format. The row is
  still audited on the fields that did parse.
* `invalid-breach-flag`: a breach value that is not a
  yes or no value.
* `malformed-row`: a row with the wrong number of
  fields. The row is skipped and reported, never a
  crash.
* `missing-ticket-id`: a row with no ticket id. The row
  is skipped and reported.

Warnings, patterns worth investigating:

* `at-risk`: an unsolved ticket within `--risk-pct`
  (default 25) percent of its target on a metric, so
  the breach is close. Exactly at target is not
  at-risk, it passes.
* `slow-urgent-first-reply`: an Urgent ticket whose
  first reply breached its target. It is a warning on
  top of the breach error, so the worst Urgent first
  replies stand out, and the summary ranks them worst
  first.
* `stale-unsolved`: an unsolved ticket older than
  `--stale-days` (default 7) days with no breach
  recorded, which usually means the policy never
  applied. Exactly at the stale limit counts as stale.

The summary reports total tickets, rows audited,
findings, errors, warnings, breached rows out of rated
rows, and total breached minutes, with breach-rate
tables per policy, per priority, per metric, and per
group, plus a ranked table of the slowest Urgent first
replies. A row is rated when its target and actual
minutes are both present, valid, non-negative, and its
metric is known; unrated rows are left out of the
breach-rate denominators, so bad data never waters the
rates down.

## Usage

Use `--group Billing` to limit all checks and breach-rate tables to rows
whose group name matches Billing. Quote names that contain spaces.

```bash
python3 zendesk_sla_doctor.py examples/sample.csv --as-of 2026-12-05
```

Captured output:

```
ERROR [malformed-row] row 24: row has 3 fields but the header has 13, so the row was skipped
ERROR [sla-breach] T-1001: first_reply breached its 30-minute target by 45 minutes (150.0% over)
WARNING [slow-urgent-first-reply] T-1001: Urgent ticket first reply took 75 minutes against a 30-minute target, 45 minutes over
ERROR [sla-breach] T-1001: total_resolution breached its 480-minute target by 120 minutes (25.0% over)
ERROR [sla-breach] T-1003: next_reply breached its 240-minute target by 60 minutes (25.0% over)
ERROR [sla-breach] T-1003: periodic_update breached its 480-minute target by 20 minutes (4.2% over)
WARNING [at-risk] T-1004: first_reply is at 14 of its 15-minute target with 1 minutes left, inside the 25% risk window
WARNING [at-risk] T-1005: total_resolution is at 1400 of its 1440-minute target with 40 minutes left, inside the 25% risk window
ERROR [no-sla-coverage] T-1006: priority is blank, so Zendesk applied no SLA policy to this ticket
ERROR [no-sla-coverage] T-1007: sla_policy is blank, so no SLA policy covered this ticket
ERROR [sla-breach] T-1008: first_reply breached its 30-minute target by 60 minutes (200.0% over)
WARNING [slow-urgent-first-reply] T-1008: Urgent ticket first reply took 90 minutes against a 30-minute target, 60 minutes over
ERROR [sla-breach] T-1009: next_reply breached its 120-minute target by 1 minutes (0.8% over)
ERROR [sla-breach] T-1010: next_reply breached its 120-minute target by 10 minutes (8.3% over)
ERROR [breach-flag-mismatch] T-1010: breach flag says no but actual_minutes 130 is over the 120-minute target
ERROR [negative-minutes] T-1011: actual_minutes -5 is negative
ERROR [unknown-metric] T-1012: metric 'escalation_time' is not one of the seven Zendesk SLA metrics
ERROR [missing-target] T-1013: breach is yes but target_minutes is blank, so the breach cannot be measured
ERROR [invalid-timestamp] T-1014: created_at 'not-a-date' is not a readable date
ERROR [sla-breach] T-1015: next_reply breached its 120-minute target by 10 minutes (8.3% over)
ERROR [sla-breach] T-1015: next_reply breached its 120-minute target by 30 minutes (25.0% over)
ERROR [sla-breach] T-1016: first_reply breached its 30-minute target by 1 minutes (3.3% over)
WARNING [slow-urgent-first-reply] T-1016: Urgent ticket first reply took 31 minutes against a 30-minute target, 1 minutes over
WARNING [at-risk] T-1019: agent_work is at 180 of its 240-minute target with 60 minutes left, inside the 25% risk window
ERROR [invalid-minutes] T-1020: actual_minutes 'abc' is not a valid number
ERROR [breach-flag-mismatch] T-1023: breach flag says yes but actual_minutes 50 is not over the 60-minute target
ERROR [breach-flag-mismatch] T-1024: breach flag says yes but no actual_minutes was recorded
ERROR [repeated-breach] T-1001: ticket breached 2 metrics: first_reply, total_resolution
ERROR [repeated-breach] T-1003: ticket breached 2 metrics: next_reply, periodic_update
ERROR [repeated-metric-breach] T-1015: metric next_reply breached 2 times on this ticket
WARNING [stale-unsolved] T-1005: unsolved ticket created 2026-11-20, 14.67 days ago, past the 7-day stale limit, with no breach recorded, so the policy may never have applied (group Billing)
WARNING [stale-unsolved] T-1017: unsolved ticket created 2026-11-15, 19.62 days ago, past the 7-day stale limit, with no breach recorded, so the policy may never have applied (group General)
WARNING [stale-unsolved] T-1019: unsolved ticket created 2026-11-28, 7 days ago, past the 7-day stale limit, with no breach recorded, so the policy may never have applied (group Technical)

Tickets: 24, rows: 27, findings: 33, errors: 24, warnings: 9
Breached rows: 10 of 23 rated rows, total breached minutes: 357

Breach rate by policy:
name               rows breached    rate
(no policy)           1        0    0.0%
Enterprise SLA        2        0    0.0%
Premium Support       4        0    0.0%
Standard Support     16       10   62.5%

Breach rate by priority:
name            rows breached    rate
(no priority)      1        0    0.0%
High               5        2   40.0%
Low                1        0    0.0%
Normal            11        4   36.4%
Urgent             5        4   80.0%

Breach rate by metric:
name               rows breached    rate
agent_work            1        0    0.0%
first_reply          10        3   30.0%
next_reply            6        5   83.3%
ownership             1        0    0.0%
periodic_update       2        1   50.0%
requester_wait        1        0    0.0%
total_resolution      2        1   50.0%

Breach rate by group:
name        rows breached    rate
Billing        7        4   57.1%
General        8        2   25.0%
Technical      8        4   50.0%

Slowest Urgent first replies (worst first):
ticket      actual  target  overrun  over %
T-1008          90      30       60  200.0%
T-1001          75      30       45  150.0%
T-1016          31      30        1    3.3%
```

The sample has 28 data rows; the malformed row 24 is
skipped, so 27 rows across 24 tickets are audited. The
headline numbers are 10 breached rows out of 23 rated
rows, 357 total breached minutes, 24 errors, and 9
warnings. The worst damage is on Standard Support at a
62.5 percent breach rate, Urgent tickets at 80 percent,
and the `next_reply` metric at 83.3 percent. The worst
single case is T-1008, an Urgent ticket whose first
reply took 90 minutes against a 30-minute target. The
boundary cases are T-1018, exactly at its 60-minute
ownership target and clean, T-1019, exactly 7 days old
and exactly at the 25 percent risk threshold, so it
gets both a stale and an at-risk warning, and T-1016,
one minute over its Urgent first reply target. T-1010
is the flag contradiction to watch: the export says no
breach, but 130 actual minutes over a 120-minute target
is a breach.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 zendesk_sla_doctor.py examples/sample.csv --as-of 2026-12-05 --check
```

On `examples/clean.csv`, four clean solved tickets, it
exits 0:

```
Tickets: 4, rows: 4, findings: 0, errors: 0, warnings: 0
Breached rows: 0 of 4 rated rows, total breached minutes: 0

All tickets clean.

Breach rate by policy:
name               rows breached    rate
Enterprise SLA        1        0    0.0%
Premium Support       1        0    0.0%
Standard Support      2        0    0.0%

Breach rate by priority:
name     rows breached    rate
High        1        0    0.0%
Low         1        0    0.0%
Normal      1        0    0.0%
Urgent      1        0    0.0%

Breach rate by metric:
name               rows breached    rate
first_reply           1        0    0.0%
next_reply            1        0    0.0%
periodic_update       1        0    0.0%
total_resolution      1        0    0.0%

Breach rate by group:
name        rows breached    rate
Billing        1        0    0.0%
General        1        0    0.0%
Technical      2        0    0.0%
```

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has two unsolved tickets
inside the risk window and nothing else, so it passes
`--check` (exit 0) and fails `--check --strict`
(exit 1):

```bash
python3 zendesk_sla_doctor.py examples/warnings-only.csv --as-of 2026-12-05 --check
python3 zendesk_sla_doctor.py examples/warnings-only.csv --as-of 2026-12-05 --check --strict
```

```
WARNING [at-risk] W-3001: first_reply is at 50 of its 60-minute target with 10 minutes left, inside the 25% risk window
WARNING [at-risk] W-3002: total_resolution is at 400 of its 480-minute target with 80 minutes left, inside the 25% risk window

Tickets: 2, rows: 2, findings: 2, errors: 0, warnings: 2
Breached rows: 0 of 2 rated rows, total breached minutes: 0

Breach rate by policy:
name               rows breached    rate
Premium Support       1        0    0.0%
Standard Support      1        0    0.0%

Breach rate by priority:
name     rows breached    rate
High        1        0    0.0%
Normal      1        0    0.0%

Breach rate by metric:
name               rows breached    rate
first_reply           1        0    0.0%
total_resolution      1        0    0.0%

Breach rate by group:
name        rows breached    rate
Billing        1        0    0.0%
Technical      1        0    0.0%
```

With a tighter risk window the borderline at-risk
ticket drops out of the sample report:

```bash
python3 zendesk_sla_doctor.py examples/sample.csv --as-of 2026-12-05 --risk-pct 10
```

That run leaves 32 findings, 24 errors, and 8
warnings: T-1019, with 60 of 240 minutes left, is no
longer inside a 10 percent window, while T-1004 and
T-1005 stay at-risk. With a longer stale window the
stale warnings drop out instead:

```bash
python3 zendesk_sla_doctor.py examples/sample.csv --as-of 2026-12-05 --stale-days 30
```

That run leaves 30 findings, 24 errors, and 6
warnings, with all three `stale-unsolved` warnings
gone. `--json` emits the summary, the four breach-rate
tables, the slowest Urgent first replies, and the
findings as JSON, and `--out` writes the report to a
file.

## Options

| Flag | Meaning |
| --- | --- |
| `--risk-pct` | An unsolved ticket within this percent of its target is at risk (default: 25) |
| `--stale-days` | An unsolved ticket older than this many days is stale (default: 7) |
| `--as-of` | Date to compare stale tickets against, for example 2026-12-05 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A breach is computed from the numbers, so a row
  whose flag says no is still a breach when actual is
  over target, and it also gets a breach-flag-mismatch
  error. A row whose flag says yes but whose actual is
  at or under target gets only the mismatch error.
* Exactly at target passes: no breach and no at-risk
  warning. One minute over fails. Exactly at the risk
  threshold is at-risk, and exactly at the stale limit
  is stale.
* A row with too many or too few fields is a
  malformed-row error and is skipped; a row with no
  ticket id is a missing-ticket-id error and is skipped.
  The rest of the file is still audited.
* A bad date is an invalid-timestamp error, and the row
  is still audited on the fields that did parse, so one
  bad date never hides the other problems on the ticket.
* When a first reply row has no actual minutes but both
  created and first reply timestamps parse, the actual
  first reply time is computed from the timestamps.
* A solved ticket never gets an at-risk or stale
  warning. A ticket counts as solved when any of its
  rows has a solved status or a solved date.
* A stale ticket gets one stale-unsolved warning per
  ticket, not one per row, and only when no breach was
  recorded on any of its rows.
* Rows with invalid, negative, or missing minutes, or
  with an unknown metric, are left out of the breach-rate
  denominators, so the rates only cover rows whose
  breach status could be measured.
* A blank line in the file is skipped silently. A ticket
  with a blank policy is grouped under `(no policy)` in
  the per-policy table, a blank priority under
  `(no priority)`, and a blank group under `(no group)`.
* `--as-of` makes runs reproducible: without it, the
  stale check compares against the current time, so the
  same export can gain stale warnings as days pass.
  The clean and warnings-only samples are built to keep
  their exit codes at any run date: clean has only
  solved tickets, and warnings-only has only at-risk
  warnings, which do not depend on the date.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

73 tests, all passing: timestamp, minutes, and breach
flag parsing, header aliases and BOM handling, breach
detection with the exactly-at-target and one-minute-over
boundaries, overrun minutes and percentages, breach flag
contradictions in both directions, at-risk detection
with the exactly-at-threshold and just-outside
boundaries and the custom risk window, no SLA coverage
for blank priority and blank policy, repeated breaches
across metrics and within one metric, slow Urgent first
replies and the worst-first ranking, stale tickets with
the exactly-at-limit and just-under boundaries and the
custom stale window, negative and invalid minutes,
unknown metrics, missing targets, invalid timestamps,
malformed rows, missing ticket ids, first reply time
computed from timestamps, summary counts and all four
breach-rate tables, text and JSON output, `--out` file
output, and `--check` and `--strict` exit codes, plus
end-to-end counts for all three shipped samples.

## License

MIT. See [LICENSE](LICENSE).
