"""Tests for zendesk_sla_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import zendesk_sla_doctor as sla

HEADER = ("ticket_id,sla_policy,metric,priority,target_minutes,"
          "actual_minutes,breach,created_at,first_reply_at,solved_at,"
          "status,group,assignee\n")
AS_OF = datetime(2026, 12, 5, tzinfo=timezone.utc)


def row(ticket="T-1", policy="Standard Support", metric="first_reply",
        priority="Normal", target="60", actual="30", breach="no",
        created="2026-12-04T09:00:00", first_reply="2026-12-04T09:30:00",
        solved="2026-12-04T11:00:00", status="solved", group="General",
        assignee="Ana Ruiz"):
    """Build one CSV row with the given field values."""
    return ",".join([ticket, policy, metric, priority, target, actual,
                     breach, created, first_reply, solved, status, group,
                     assignee]) + "\n"


class AuditCase(unittest.TestCase):
    """Base case that audits CSV text held in a temp file."""

    def audit_text(self, text, as_of=AS_OF, **kwargs):
        """Audit CSV text, returning the report dict."""
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(text)
            path = handle.name
        try:
            return sla.audit(path, as_of=as_of, **kwargs)
        finally:
            os.unlink(path)

    def findings_for(self, report, rule):
        """Return the findings in a report with the given rule."""
        return [f for f in report["findings"] if f["rule"] == rule]


class TestParsing(AuditCase):
    """Timestamp, minutes, and breach flag parsing."""

    def test_parse_timestamp_iso(self):
        parsed = sla.parse_timestamp("2026-12-01T09:30:00")
        self.assertEqual(parsed, datetime(2026, 12, 1, 9, 30,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_zulu(self):
        parsed = sla.parse_timestamp("2026-12-01T09:30:00Z")
        self.assertEqual(parsed, datetime(2026, 12, 1, 9, 30,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_with_offset(self):
        parsed = sla.parse_timestamp("2026-12-01T09:30:00+05:00")
        self.assertEqual(parsed.hour, 9)
        self.assertIsNotNone(parsed.tzinfo)

    def test_parse_timestamp_date_only(self):
        parsed = sla.parse_timestamp("2026-12-01")
        self.assertEqual(parsed, datetime(2026, 12, 1,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_day_month_year(self):
        parsed = sla.parse_timestamp("01/12/2026")
        self.assertEqual(parsed, datetime(2026, 12, 1,
                                          tzinfo=timezone.utc))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(sla.parse_timestamp("not-a-date"))
        self.assertIsNone(sla.parse_timestamp(""))
        self.assertIsNone(sla.parse_timestamp(None))

    def test_parse_minutes(self):
        self.assertEqual(sla.parse_minutes("60"), 60)
        self.assertEqual(sla.parse_minutes("45.5"), sla.Decimal("45.5"))
        self.assertEqual(sla.parse_minutes("1,200"), 1200)
        self.assertIsNone(sla.parse_minutes(""))
        self.assertIsNone(sla.parse_minutes("abc"))

    def test_parse_breach_flag(self):
        self.assertTrue(sla.parse_breach_flag("yes"))
        self.assertTrue(sla.parse_breach_flag("TRUE"))
        self.assertTrue(sla.parse_breach_flag("1"))
        self.assertFalse(sla.parse_breach_flag("no"))
        self.assertFalse(sla.parse_breach_flag("false"))
        self.assertFalse(sla.parse_breach_flag("0"))
        self.assertIsNone(sla.parse_breach_flag(""))
        self.assertIsNone(sla.parse_breach_flag("maybe"))

    def test_header_aliases_and_bom(self):
        text = ("\ufeffticket,policy,sla_metric,priority,target,actual,"
                "breached,created,first_reply,solved,state,group,agent\n"
                + row(ticket="T-9", breach="yes", actual="90"))
        report = self.audit_text(text)
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 1)

    def test_missing_metric_column_errors(self):
        text = "ticket_id,sla_policy\nT-1,Standard Support\n"
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(text)
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                sla.audit(path, as_of=AS_OF)
        finally:
            os.unlink(path)

    def test_empty_file(self):
        # A file with no header is not a valid export, so it errors.
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write("")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                sla.audit(path, as_of=AS_OF)
        finally:
            os.unlink(path)


class TestBreach(AuditCase):
    """Breach detection and its boundaries."""

    def test_one_minute_over_fails(self):
        report = self.audit_text(HEADER + row(actual="61", breach="yes"))
        found = self.findings_for(report, "sla-breach")
        self.assertEqual(len(found), 1)
        self.assertIn("by 1 minutes", found[0]["message"])
        self.assertIn("1.7% over", found[0]["message"])

    def test_exactly_at_target_passes(self):
        report = self.audit_text(HEADER + row(actual="60", breach="no"))
        self.assertEqual(report["summary"]["findings"], 0)
        self.assertEqual(report["summary"]["breached_rows"], 0)

    def test_one_minute_under_passes(self):
        report = self.audit_text(HEADER + row(actual="59", breach="no"))
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 0)

    def test_overrun_minutes_and_percent(self):
        report = self.audit_text(HEADER + row(actual="90", breach="yes"))
        found = self.findings_for(report, "sla-breach")
        self.assertIn("by 30 minutes", found[0]["message"])
        self.assertIn("50.0% over", found[0]["message"])
        self.assertEqual(report["summary"]["total_breached_minutes"], 30.0)

    def test_breach_flag_yes_but_actual_under_target(self):
        report = self.audit_text(HEADER + row(actual="50", breach="yes"))
        found = self.findings_for(report, "breach-flag-mismatch")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 0)

    def test_breach_flag_no_but_actual_over_target(self):
        report = self.audit_text(HEADER + row(actual="70", breach="no"))
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 1)
        found = self.findings_for(report, "breach-flag-mismatch")
        self.assertEqual(len(found), 1)

    def test_breach_flag_yes_but_no_actual(self):
        report = self.audit_text(HEADER + row(
            actual="", breach="yes", first_reply=""))
        found = self.findings_for(report, "breach-flag-mismatch")
        self.assertEqual(len(found), 1)
        self.assertIn("no actual_minutes", found[0]["message"])

    def test_invalid_breach_flag(self):
        report = self.audit_text(HEADER + row(breach="maybe"))
        found = self.findings_for(report, "invalid-breach-flag")
        self.assertEqual(len(found), 1)

    def test_all_seven_metrics_breach(self):
        text = HEADER
        for index, metric in enumerate(sla.METRICS):
            text += row(ticket="T-%d" % index, metric=metric,
                        actual="61", breach="yes")
        report = self.audit_text(text)
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 7)


class TestAtRisk(AuditCase):
    """At-risk detection and the risk threshold boundary."""

    def open_row(self, **kwargs):
        """Build an unsolved row with a first reply timestamp."""
        kwargs.setdefault("status", "open")
        kwargs.setdefault("solved", "")
        return row(**kwargs)

    def test_exactly_at_risk_threshold_is_at_risk(self):
        # 180 of 240 leaves 60 minutes, exactly 25 percent.
        report = self.audit_text(HEADER + self.open_row(
            metric="agent_work", target="240", actual="180"))
        self.assertEqual(len(self.findings_for(report, "at-risk")), 1)

    def test_just_outside_risk_threshold_is_not_at_risk(self):
        # 179 of 240 leaves 61 minutes, just over 25 percent.
        report = self.audit_text(HEADER + self.open_row(
            metric="agent_work", target="240", actual="179"))
        self.assertEqual(len(self.findings_for(report, "at-risk")), 0)

    def test_exactly_at_target_is_not_at_risk(self):
        report = self.audit_text(HEADER + self.open_row(actual="60"))
        self.assertEqual(len(self.findings_for(report, "at-risk")), 0)
        self.assertEqual(report["summary"]["findings"], 0)

    def test_solved_ticket_is_not_at_risk(self):
        report = self.audit_text(HEADER + row(
            metric="agent_work", target="240", actual="180"))
        self.assertEqual(len(self.findings_for(report, "at-risk")), 0)

    def test_custom_risk_pct(self):
        report = self.audit_text(HEADER + self.open_row(
            metric="agent_work", target="240", actual="200"), risk_pct=10)
        self.assertEqual(len(self.findings_for(report, "at-risk")), 0)
        report = self.audit_text(HEADER + self.open_row(
            metric="agent_work", target="240", actual="200"), risk_pct=20)
        self.assertEqual(len(self.findings_for(report, "at-risk")), 1)

    def test_breached_ticket_is_not_at_risk(self):
        report = self.audit_text(HEADER + self.open_row(
            actual="61", breach="yes"))
        self.assertEqual(len(self.findings_for(report, "at-risk")), 0)


class TestCoverage(AuditCase):
    """No SLA coverage checks."""

    def test_blank_priority(self):
        report = self.audit_text(HEADER + row(priority=""))
        found = self.findings_for(report, "no-sla-coverage")
        self.assertEqual(len(found), 1)
        self.assertIn("priority is blank", found[0]["message"])

    def test_blank_policy(self):
        report = self.audit_text(HEADER + row(policy=""))
        found = self.findings_for(report, "no-sla-coverage")
        self.assertEqual(len(found), 1)
        self.assertIn("sla_policy is blank", found[0]["message"])

    def test_blank_priority_and_policy_is_one_finding(self):
        # Blank priority takes the first branch, so one finding.
        report = self.audit_text(HEADER + row(policy="", priority=""))
        self.assertEqual(
            len(self.findings_for(report, "no-sla-coverage")), 1)


class TestRepeatedBreach(AuditCase):
    """Repeated breach checks across metrics and rows."""

    def test_two_metrics_breached(self):
        text = HEADER + row(metric="first_reply", actual="70", breach="yes")
        text += row(metric="total_resolution", target="480", actual="500",
                    breach="yes")
        report = self.audit_text(text)
        found = self.findings_for(report, "repeated-breach")
        self.assertEqual(len(found), 1)
        self.assertIn("2 metrics", found[0]["message"])

    def test_single_breach_is_not_repeated(self):
        report = self.audit_text(HEADER + row(actual="70", breach="yes"))
        self.assertEqual(len(self.findings_for(report, "repeated-breach")), 0)

    def test_same_metric_breached_twice(self):
        text = HEADER + row(metric="next_reply", target="120",
                            actual="130", breach="yes")
        text += row(metric="next_reply", target="120", actual="150",
                    breach="yes")
        report = self.audit_text(text)
        found = self.findings_for(report, "repeated-metric-breach")
        self.assertEqual(len(found), 1)
        self.assertIn("breached 2 times", found[0]["message"])
        self.assertEqual(
            len(self.findings_for(report, "repeated-breach")), 0)

    def test_same_metric_breached_once_is_not_repeated(self):
        text = HEADER + row(metric="next_reply", target="120",
                            actual="130", breach="yes")
        text += row(metric="next_reply", target="120", actual="100",
                    breach="no")
        report = self.audit_text(text)
        self.assertEqual(
            len(self.findings_for(report, "repeated-metric-breach")), 0)


class TestUrgentFirstReply(AuditCase):
    """Slow first reply on Urgent tickets, ranked worst first."""

    def test_urgent_breach_gets_slow_warning(self):
        report = self.audit_text(HEADER + row(
            priority="Urgent", actual="90", breach="yes"))
        found = self.findings_for(report, "slow-urgent-first-reply")
        self.assertEqual(len(found), 1)

    def test_non_urgent_breach_gets_no_slow_warning(self):
        report = self.audit_text(HEADER + row(
            priority="High", actual="90", breach="yes"))
        self.assertEqual(
            len(self.findings_for(report, "slow-urgent-first-reply")), 0)

    def test_urgent_first_reply_under_target_gets_no_warning(self):
        report = self.audit_text(HEADER + row(
            priority="Urgent", actual="20", breach="no"))
        self.assertEqual(
            len(self.findings_for(report, "slow-urgent-first-reply")), 0)

    def test_urgent_non_first_reply_metric_gets_no_warning(self):
        report = self.audit_text(HEADER + row(
            priority="Urgent", metric="total_resolution", target="480",
            actual="600", breach="yes"))
        self.assertEqual(
            len(self.findings_for(report, "slow-urgent-first-reply")), 0)

    def test_slowest_table_is_ranked_worst_first(self):
        text = HEADER
        text += row(ticket="T-1", priority="Urgent", actual="70",
                    breach="yes")
        text += row(ticket="T-2", priority="Urgent", actual="120",
                    breach="yes")
        text += row(ticket="T-3", priority="Urgent", actual="61",
                    breach="yes")
        report = self.audit_text(text)
        table = report["slowest_urgent_first_replies"]
        self.assertEqual([item["ticket"] for item in table],
                         ["T-2", "T-1", "T-3"])
        self.assertEqual(table[0]["overrun_minutes"], 60.0)

    def test_slowest_table_is_empty_without_urgent_breaches(self):
        report = self.audit_text(HEADER + row(actual="30", breach="no"))
        self.assertEqual(report["slowest_urgent_first_replies"], [])


class TestStale(AuditCase):
    """Stale unsolved ticket detection and its boundary."""

    def stale_row(self, created, **kwargs):
        """Build an unsolved row created on the given date."""
        kwargs.setdefault("status", "open")
        kwargs.setdefault("solved", "")
        kwargs.setdefault("created", created)
        return row(**kwargs)

    def test_exactly_at_stale_threshold_is_stale(self):
        # Created 2026-11-28, as-of 2026-12-05: exactly 7 days.
        report = self.audit_text(HEADER + self.stale_row("2026-11-28"))
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 1)

    def test_just_under_stale_threshold_is_not_stale(self):
        # Created 2026-11-28T00:00:01, just under 7 days old.
        report = self.audit_text(
            HEADER + self.stale_row("2026-11-28T00:00:01"))
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 0)

    def test_solved_ticket_is_not_stale(self):
        report = self.audit_text(HEADER + row(created="2026-11-01"))
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 0)

    def test_breached_ticket_is_not_stale(self):
        report = self.audit_text(HEADER + self.stale_row(
            "2026-11-01", actual="90", breach="yes"))
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 0)

    def test_custom_stale_days(self):
        report = self.audit_text(HEADER + self.stale_row("2026-12-01"),
                                 stale_days=3)
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 1)
        report = self.audit_text(HEADER + self.stale_row("2026-12-01"),
                                 stale_days=30)
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 0)

    def test_one_stale_finding_per_ticket(self):
        text = HEADER + self.stale_row("2026-11-01")
        text += self.stale_row("2026-11-01", ticket="T-1",
                               metric="next_reply", target="120",
                               actual="60")
        report = self.audit_text(text)
        self.assertEqual(len(self.findings_for(report, "stale-unsolved")), 1)


class TestBadData(AuditCase):
    """Bad data checks."""

    def test_negative_target(self):
        report = self.audit_text(HEADER + row(target="-10", actual="30"))
        found = self.findings_for(report, "negative-minutes")
        self.assertEqual(len(found), 1)
        self.assertIn("target_minutes -10", found[0]["message"])

    def test_negative_actual(self):
        report = self.audit_text(HEADER + row(actual="-5"))
        found = self.findings_for(report, "negative-minutes")
        self.assertEqual(len(found), 1)

    def test_negative_minutes_are_not_rated(self):
        report = self.audit_text(HEADER + row(actual="-5"))
        self.assertEqual(report["summary"]["rated_rows"], 0)

    def test_unknown_metric(self):
        report = self.audit_text(HEADER + row(metric="escalation_time"))
        found = self.findings_for(report, "unknown-metric")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(self.findings_for(report, "sla-breach")), 0)

    def test_missing_target_on_breached_row(self):
        report = self.audit_text(HEADER + row(target="", breach="yes"))
        found = self.findings_for(report, "missing-target")
        self.assertEqual(len(found), 1)

    def test_missing_target_on_clean_row_is_not_an_error(self):
        report = self.audit_text(HEADER + row(target="", breach="no"))
        self.assertEqual(len(self.findings_for(report, "missing-target")), 0)

    def test_invalid_timestamp(self):
        report = self.audit_text(HEADER + row(created="not-a-date"))
        found = self.findings_for(report, "invalid-timestamp")
        self.assertEqual(len(found), 1)
        self.assertIn("created_at", found[0]["message"])

    def test_invalid_minutes(self):
        report = self.audit_text(HEADER + row(actual="abc"))
        found = self.findings_for(report, "invalid-minutes")
        self.assertEqual(len(found), 1)

    def test_malformed_row(self):
        text = HEADER + "T-1,Standard Support,first_reply\n"
        text += row(ticket="T-2")
        report = self.audit_text(text)
        found = self.findings_for(report, "malformed-row")
        self.assertEqual(len(found), 1)
        self.assertEqual(report["summary"]["rows"], 1)

    def test_missing_ticket_id(self):
        report = self.audit_text(HEADER + row(ticket=""))
        found = self.findings_for(report, "missing-ticket-id")
        self.assertEqual(len(found), 1)
        self.assertEqual(report["summary"]["rows"], 0)

    def test_blank_lines_skipped(self):
        text = HEADER + "\n" + row() + "\n"
        report = self.audit_text(text)
        self.assertEqual(report["summary"]["rows"], 1)

    def test_first_reply_actual_from_timestamps(self):
        # No actual_minutes, but created and first reply give 75.
        text = HEADER + row(actual="", breach="yes",
                            created="2026-12-04T09:00:00",
                            first_reply="2026-12-04T10:15:00")
        report = self.audit_text(text)
        found = self.findings_for(report, "sla-breach")
        self.assertEqual(len(found), 1)
        self.assertIn("by 15 minutes", found[0]["message"])


class TestSummary(AuditCase):
    """Summary counts and breach-rate tables."""

    def test_summary_counts(self):
        text = HEADER
        text += row(ticket="T-1", actual="90", breach="yes")
        text += row(ticket="T-2", actual="30", breach="no")
        text += row(ticket="T-2", metric="next_reply", target="120",
                    actual="100", breach="no")
        report = self.audit_text(text)
        summary = report["summary"]
        self.assertEqual(summary["tickets"], 2)
        self.assertEqual(summary["rows"], 3)
        self.assertEqual(summary["breached_rows"], 1)
        self.assertEqual(summary["rated_rows"], 3)
        self.assertEqual(summary["total_breached_minutes"], 30.0)

    def test_breach_rate_by_policy(self):
        text = HEADER
        text += row(ticket="T-1", policy="Standard Support", actual="90",
                    breach="yes")
        text += row(ticket="T-2", policy="Standard Support", actual="30",
                    breach="no")
        text += row(ticket="T-3", policy="Premium Support", actual="30",
                    breach="no")
        report = self.audit_text(text)
        table = {item["name"]: item
                 for item in report["breach_rate_by_policy"]}
        self.assertEqual(table["Standard Support"]["breach_rate_pct"], 50.0)
        self.assertEqual(table["Premium Support"]["breach_rate_pct"], 0.0)

    def test_breach_rate_by_priority_and_metric_and_group(self):
        text = HEADER
        text += row(ticket="T-1", priority="Urgent", actual="90",
                    breach="yes", group="Billing")
        text += row(ticket="T-2", priority="Urgent", actual="30",
                    breach="no", group="Billing")
        report = self.audit_text(text)
        by_priority = {item["name"]: item
                       for item in report["breach_rate_by_priority"]}
        self.assertEqual(by_priority["Urgent"]["breach_rate_pct"], 50.0)
        by_metric = {item["name"]: item
                     for item in report["breach_rate_by_metric"]}
        self.assertEqual(by_metric["first_reply"]["rows"], 2)
        by_group = {item["name"]: item
                    for item in report["breach_rate_by_group"]}
        self.assertEqual(by_group["Billing"]["breached"], 1)


class TestOutput(AuditCase):
    """Text, JSON, file output, and exit codes."""

    def run_main(self, args):
        """Run main with argv, capturing stdout and the exit code."""
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = sla.main(args)
        return code, buffer.getvalue()

    def test_text_output_contains_summary(self):
        report = self.audit_text(HEADER + row(actual="90", breach="yes"))
        text = sla.render_text(report)
        self.assertIn("ERROR [sla-breach] T-1:", text)
        self.assertIn("Tickets: 1, rows: 1, findings: 1", text)
        self.assertIn("Breach rate by policy:", text)
        self.assertIn("total breached minutes: 30", text)

    def test_clean_output_says_all_clean(self):
        report = self.audit_text(HEADER + row())
        text = sla.render_text(report)
        self.assertIn("All tickets clean.", text)

    def test_json_output(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(HEADER + row(actual="90", breach="yes"))
            path = handle.name
        try:
            code, output = self.run_main(
                [path, "--json", "--as-of", "2026-12-05"])
        finally:
            os.unlink(path)
        self.assertEqual(code, 0)
        parsed = json.loads(output)
        self.assertEqual(parsed["summary"]["errors"], 1)
        self.assertEqual(parsed["findings"][0]["rule"], "sla-breach")

    def test_check_exits_1_on_errors(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(HEADER + row(actual="90", breach="yes"))
            path = handle.name
        try:
            code, _ = self.run_main([path, "--check"])
        finally:
            os.unlink(path)
        self.assertEqual(code, 1)

    def test_check_exits_0_when_clean(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(HEADER + row())
            path = handle.name
        try:
            code, _ = self.run_main([path, "--check"])
        finally:
            os.unlink(path)
        self.assertEqual(code, 0)

    def test_strict_exits_1_on_warnings(self):
        text = HEADER + row(status="open", solved="", actual="50")
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(text)
            path = handle.name
        try:
            code, _ = self.run_main([path, "--check"])
            self.assertEqual(code, 0)
            code, _ = self.run_main([path, "--check", "--strict"])
            self.assertEqual(code, 1)
        finally:
            os.unlink(path)

    def test_out_writes_file(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(HEADER + row())
            csv_path = handle.name
        out_path = csv_path + ".out"
        try:
            code, output = self.run_main([csv_path, "--out", out_path])
            self.assertEqual(code, 0)
            with open(out_path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), output)
        finally:
            os.unlink(csv_path)
            if os.path.exists(out_path):
                os.unlink(out_path)

    def test_bad_as_of_exits_2(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            handle.write(HEADER + row())
            path = handle.name
        try:
            with self.assertRaises(SystemExit) as caught:
                self.run_main([path, "--as-of", "not-a-date"])
            self.assertEqual(caught.exception.code, 2)
        finally:
            os.unlink(path)

    def test_missing_file_exits_2(self):
        code, _ = self.run_main(["/tmp/does-not-exist-sla.csv"])
        self.assertEqual(code, 2)

    def test_breached_out_writes_csv_and_keeps_check_exit_1(self):
        import csv
        sample_csv = os.path.join(
            os.path.dirname(__file__), "..", "samples", "sample_sla.csv"
        )
        if not os.path.exists(sample_csv):
            self.skipTest("sample_sla.csv not found")
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as handle:
            out_path = handle.name
        try:
            code, output = self.run_main(
                [sample_csv, "--check", "--breached-out", out_path]
            )
            self.assertEqual(code, 1)
            self.assertIn(out_path, output)
            with open(out_path, encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 10)
            match = [
                r for r in rows
                if r["ticket_id"] == "T-1008" and r["metric"] == "first_reply"
            ]
            self.assertEqual(len(match), 1)
            self.assertEqual(match[0]["target_minutes"], "30")
            self.assertEqual(match[0]["actual_minutes"], "90")
            self.assertEqual(match[0]["overrun_minutes"], "60")
            self.assertEqual(match[0]["overrun_pct"], "200.0")
        finally:
            if os.path.exists(out_path):
                os.unlink(out_path)


class TestSamples(unittest.TestCase):
    """End-to-end checks on the shipped example files."""

    def setUp(self):
        self.base = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "examples")

    def test_group_filter(self):
        path = os.path.join(self.base, "sample.csv")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(sla.main([path, "--as-of", "2026-12-05", "--json",
                                       "--group", "Billing"]), 0)
        report = json.loads(output.getvalue())
        expected = {"tickets": 7, "rows": 8, "findings": 9, "errors": 7,
                    "warnings": 2, "breached_rows": 4, "rated_rows": 7,
                    "total_breached_minutes": 51}
        for key, value in expected.items():
            self.assertEqual(report["summary"][key], value, key)
        self.assertEqual([g["name"] for g in report["breach_rate_by_group"]],
                         ["Billing"])

    def test_sample_counts(self):
        report = sla.audit(os.path.join(self.base, "sample.csv"),
                           as_of=AS_OF)
        summary = report["summary"]
        self.assertEqual(summary["tickets"], 24)
        self.assertEqual(summary["rows"], 27)
        self.assertEqual(summary["findings"], 33)
        self.assertEqual(summary["errors"], 24)
        self.assertEqual(summary["warnings"], 9)
        self.assertEqual(summary["breached_rows"], 10)
        self.assertEqual(summary["rated_rows"], 23)
        self.assertEqual(summary["total_breached_minutes"], 357.0)

    def test_sample_breach_rates(self):
        report = sla.audit(os.path.join(self.base, "sample.csv"),
                           as_of=AS_OF)
        by_policy = {item["name"]: item
                     for item in report["breach_rate_by_policy"]}
        self.assertEqual(by_policy["Standard Support"]["breach_rate_pct"],
                         62.5)
        by_priority = {item["name"]: item
                       for item in report["breach_rate_by_priority"]}
        self.assertEqual(by_priority["Urgent"]["breach_rate_pct"], 80.0)
        by_metric = {item["name"]: item
                     for item in report["breach_rate_by_metric"]}
        self.assertAlmostEqual(by_metric["next_reply"]["breach_rate_pct"],
                               83.3, places=1)
        self.assertEqual(
            [item["ticket"]
             for item in report["slowest_urgent_first_replies"]],
            ["T-1008", "T-1001", "T-1016"])

    def test_clean_sample(self):
        report = sla.audit(os.path.join(self.base, "clean.csv"),
                           as_of=AS_OF)
        self.assertEqual(report["summary"]["findings"], 0)
        code = sla.main([os.path.join(self.base, "clean.csv"), "--check"])
        self.assertEqual(code, 0)

    def test_warnings_only_sample(self):
        report = sla.audit(os.path.join(self.base, "warnings-only.csv"),
                           as_of=AS_OF)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["summary"]["warnings"], 2)
        code = sla.main([os.path.join(self.base, "warnings-only.csv"),
                         "--check"])
        self.assertEqual(code, 0)
        code = sla.main([os.path.join(self.base, "warnings-only.csv"),
                         "--check", "--strict"])
        self.assertEqual(code, 1)

    def test_most_findings_table(self):
        report = sla.audit(os.path.join(self.base, "sample.csv"),
                           as_of=AS_OF)
        text = sla.render_text(report)
        section = text.split("Tickets with the most findings:\n")[1].split(
            "\n\n")[0]
        rows = [line.split() for line in section.splitlines()[1:]]
        self.assertEqual(
            rows,
            [
                ["T-1001", "4"],
                ["T-1003", "3"],
                ["T-1015", "3"],
                ["T-1005", "2"],
                ["T-1008", "2"],
            ],
        )
        self.assertNotIn("row 24", section)
        clean = sla.audit(os.path.join(self.base, "clean.csv"), as_of=AS_OF)
        self.assertNotIn("Tickets with the most findings:",
                         sla.render_text(clean))


if __name__ == "__main__":
    unittest.main()
