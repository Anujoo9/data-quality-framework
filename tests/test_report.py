"""Unit tests for the static HTML report renderer."""

from __future__ import annotations

from pathlib import Path

from dqframework.checks.base import CheckResult, CheckStatus
from dqframework.report import render_html_report, write_html_report
from dqframework.runner import RunSummary


def _sample_summary() -> RunSummary:
    results = [
        CheckResult(
            check_name="row_count_threshold:customers",
            table="customers",
            status=CheckStatus.PASS,
            metric_value=100,
            threshold="min=1, max=1000",
            message="Row count 100 within [1, 1000]",
        ),
        CheckResult(
            check_name="null_percentage:customers",
            table="customers",
            status=CheckStatus.FAIL,
            metric_value=25.0,
            threshold="max_percent=10.0",
            message="25 rows have NULL 'email'",
        ),
    ]
    return RunSummary(results=results)


def test_render_html_report_contains_key_data():
    html_output = render_html_report(_sample_summary(), title="Test Report")

    assert "<!doctype html>" in html_output.lower()
    assert "Test Report" in html_output
    assert "PASS" in html_output
    assert "FAIL" in html_output
    assert "customers" in html_output
    assert "QUALITY GATE FAILED" in html_output


def test_render_html_report_escapes_html_in_messages():
    results = [
        CheckResult(
            check_name="x:t",
            table="t",
            status=CheckStatus.FAIL,
            metric_value=1,
            threshold=None,
            message="<script>alert('xss')</script>",
        )
    ]
    html_output = render_html_report(RunSummary(results=results))

    assert "<script>alert" not in html_output
    assert "&lt;script&gt;" in html_output


def test_write_html_report_creates_file(tmp_path: Path):
    output_path = tmp_path / "nested" / "report.html"

    written = write_html_report(_sample_summary(), output_path)

    assert written == output_path
    assert output_path.exists()
    assert "customers" in output_path.read_text()


def test_all_pass_summary_shows_success_banner():
    results = [
        CheckResult(
            check_name="row_count_threshold:t",
            table="t",
            status=CheckStatus.PASS,
            metric_value=1,
            threshold=None,
            message="ok",
        )
    ]
    html_output = render_html_report(RunSummary(results=results))

    assert "ALL CHECKS PASSED" in html_output
