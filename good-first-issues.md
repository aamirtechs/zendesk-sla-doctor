# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a worst-offenders table

Title: Show the tickets with the most findings

Description: After the breach-rate tables, print a short
table of the five tickets with the most findings (ticket
id, findings), so a support lead can see at a glance
which tickets need the most work. Findings are counted
per ticket id, and the malformed-row finding (ticket
"row 24") is left out. Ties should break by ticket id.

Difficulty: Easy

Acceptance criteria: the table appears in text output
with the correct top five for the sample file (T-1001
with 4 findings first, then T-1003 and T-1015 with 3
each, then T-1005 and T-1008 with 2 each, in id order);
JSON output is unchanged; a test checks the table rows.

## 2. Add a group filter

Title: Let teams audit one group at a time

Description: Add a --group flag that audits only the
rows in one group, so a team can clean up Billing
without wading through every other group. The
breach-rate tables then show only that group, and the
repeated-breach and stale checks only consider tickets
inside the filter.

Difficulty: Easy

Acceptance criteria: with --group Billing the sample
report covers 7 tickets and 8 rows with 9 findings, 7
errors, and 2 warnings, 4 breached rows out of 7 rated
rows, and 51 total breached minutes, and the per-group
table has only the Billing row; a test covers the
filter; README documents the flag.

## 3. Report the single worst breach in the summary

Title: Print the breach furthest over target

Description: Add one line to the text summary naming
the single breach with the largest overrun in minutes
(ticket id, metric, target, actual, overrun minutes,
overrun percent), so a support lead can act on the
worst case without reading every finding. When nothing
breached, the line is omitted.

Difficulty: Easy

Acceptance criteria: the line appears for the sample
file naming T-1001, total_resolution, 480-minute
target, 600 actual, 120 minutes over, 25.0 percent; it
is absent for the clean file; JSON output is unchanged;
a test checks both cases.

## 4. Export the breached rows to a file

Title: Write breached rows to a CSV with --breached-out

Description: Add a --breached-out flag that writes one
row per breached metric row to a CSV file (ticket_id,
metric, priority, target_minutes, actual_minutes,
overrun_minutes, overrun_pct), so the breach list can
go straight into a spreadsheet or a follow-up ticket.
The text report is unchanged apart from one line naming
the output file.

Difficulty: Easy

Acceptance criteria: with --breached-out on the sample
file the output has a header plus 10 data rows,
including T-1008 first_reply with target 30, actual
90, overrun 60, and 200.0 percent; the run still exits
1 with --check; a test checks the file contents.
