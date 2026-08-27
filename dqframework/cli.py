"""Command-line entrypoint: ``dq-check``.

Runs a YAML-configured suite of checks against a SQLAlchemy connection
string and prints a report. Exits non-zero on any FAIL or ERROR so it
composes cleanly as a gate in CI, an Airflow ``BashOperator``/``PythonOperator``,
or a plain cron job (see the README's "Design Notes" for wiring examples).
"""

from __future__ import annotations

import logging
import sys

import click
from sqlalchemy import create_engine

from dqframework.checks.base import CheckStatus
from dqframework.report import write_html_report
from dqframework.runner import ConfigError, Runner

try:
    from rich.console import Console
    from rich.table import Table

    _HAS_RICH = True
except ImportError:  # pragma: no cover - rich is a normal dependency, but degrade gracefully
    _HAS_RICH = False

logger = logging.getLogger(__name__)

_STATUS_STYLE = {
    CheckStatus.PASS: "bold green",
    CheckStatus.FAIL: "bold red",
    CheckStatus.ERROR: "bold yellow",
}


@click.group()
@click.option("--verbose", is_flag=True, help="Enable debug logging.")
def cli(verbose: bool) -> None:
    """dqframework: config-driven data quality checks for any SQLAlchemy database."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@cli.command("run")
@click.option(
    "--config", "config_path", required=True, type=click.Path(exists=True), help="Path to checks YAML config."
)
@click.option(
    "--conn-string",
    required=True,
    help="SQLAlchemy connection string, e.g. postgresql+psycopg2://user:pass@host/db",
)
@click.option(
    "--html-report",
    "html_report_path",
    default=None,
    type=click.Path(),
    help="Optional path to also write a static HTML report.",
)
def run(config_path: str, conn_string: str, html_report_path: str | None) -> None:
    """Run all checks in CONFIG against CONN-STRING and print a report.

    Exits with status 1 if any check FAILed or ERRORed, 0 if all passed.
    """
    try:
        engine = create_engine(conn_string)
        runner = Runner.from_config_file(engine, config_path)
        summary = runner.run()
    except ConfigError as exc:
        click.secho(f"Config error: {exc}", fg="red", err=True)
        sys.exit(2)

    _print_report(summary)

    if html_report_path:
        written = write_html_report(summary, html_report_path)
        click.echo(f"\nHTML report written to {written}")

    if not summary.ok:
        sys.exit(1)


def _print_report(summary) -> None:  # noqa: ANN001 - RunSummary, avoid import cycle in signature
    if _HAS_RICH:
        _print_report_rich(summary)
    else:
        _print_report_plain(summary)


def _print_report_rich(summary) -> None:  # noqa: ANN001
    console = Console()
    table = Table(title="Data Quality Report", show_lines=False)
    table.add_column("Status")
    table.add_column("Table")
    table.add_column("Check")
    table.add_column("Metric")
    table.add_column("Threshold")
    table.add_column("Message", overflow="fold")

    for result in summary.results:
        style = _STATUS_STYLE[result.status]
        check_short_name = result.check_name.split(":", 1)[0]
        table.add_row(
            f"[{style}]{result.status.value}[/{style}]",
            result.table,
            check_short_name,
            str(result.metric_value),
            str(result.threshold),
            result.message,
        )

    console.print(table)

    summary_style = "bold green" if summary.ok else "bold red"
    overall = "ALL CHECKS PASSED" if summary.ok else "QUALITY GATE FAILED"
    console.print(
        f"\n[{summary_style}]{overall}[/{summary_style}] "
        f"({summary.passed} passed, {summary.failed} failed, {summary.errored} errors, "
        f"{summary.total} total)"
    )


def _print_report_plain(summary) -> None:  # noqa: ANN001
    header = f"{'STATUS':<7} {'TABLE':<20} {'CHECK':<22} {'METRIC':<12} {'THRESHOLD':<28} MESSAGE"
    print(header)
    print("-" * len(header))
    for result in summary.results:
        check_short_name = result.check_name.split(":", 1)[0]
        print(
            f"{result.status.value:<7} {result.table:<20} {check_short_name:<22} "
            f"{str(result.metric_value):<12} {str(result.threshold):<28} {result.message}"
        )
    overall = "ALL CHECKS PASSED" if summary.ok else "QUALITY GATE FAILED"
    print(
        f"\n{overall} ({summary.passed} passed, {summary.failed} failed, "
        f"{summary.errored} errors, {summary.total} total)"
    )


def main() -> None:
    """Setuptools console_script entrypoint."""
    cli()


if __name__ == "__main__":
    main()
