# dqframework — Data Quality & Observability Framework

A small, extensible Python library and CLI for automated, config-driven data
quality checks on any SQLAlchemy-supported database. Point it at a YAML
config describing your tables and the checks that should hold true for
each, and it runs them, prints a report, writes an optional static HTML
dashboard, and exits non-zero on any failure — so it drops cleanly into a
CI pipeline, an Airflow DAG, or a cron job as a quality gate.

## Why this exists

At Gemini Solutions, I built automated data-freshness and quality
monitoring across 90+ production Snowflake tables, cutting manual QA
effort by roughly 70% — daily spot-checks and ad-hoc SQL replaced by a
standing suite of automated checks that flagged problems (stale loads,
null spikes, orphaned keys, out-of-range enums) before they reached
downstream reports.

This repository is **not** that codebase — it doesn't reuse any
employer code, config, table names, or the specific 90+/70% figures as
claims about this tool. It's a from-scratch, generalized, open-source
version of the *idea*: a reusable framework anyone can point at their own
warehouse (Postgres, Snowflake, or anything else SQLAlchemy speaks) to get
the same category of automated checks, built to be read, extended, and
reasoned about by someone other than me.

## What's actually verified here vs. documented design intent

To be precise about what this repo demonstrates:

- **Verified**: every check runs correctly against a real local
  **PostgreSQL 16** database (see "Sample Output" below, captured from an
  actual run, and `tests/test_integration_postgres.py`, which runs the
  full stack against that same database).
- **Verified**: check *logic* is unit-tested against in-memory **SQLite**
  (`tests/test_*.py` outside the integration test file).
- **Documented design intent, not verified**: the framework is built
  exclusively on SQLAlchemy Core (no Postgres- or Snowflake-specific SQL
  anywhere), so the same check classes and YAML configs should run
  unmodified against **Snowflake** via the `snowflake-sqlalchemy` dialect
  — just by changing the connection string
  (`snowflake://user:pass@account/db/schema?warehouse=...`). I do not have
  a Snowflake instance available in this environment, so this has **not**
  been run against real Snowflake. If you have an account, it should be a
  connection-string change away — see "Design Notes" for why that's a
  reasonable claim given how the checks are built, not just an assumption.

## Architecture

```mermaid
flowchart TD
    subgraph Config
        YAML[checks.yaml<br/>tables + checks + thresholds]
    end

    subgraph dqframework
        Runner[Runner]
        Registry[CHECK_REGISTRY]
        subgraph Checks
            RC[RowCountThreshold]
            NP[NullPercentage]
            FR[Freshness]
            UQ[Uniqueness]
            AV[AcceptedValues]
            RI[ReferentialIntegrity]
        end
        Report[report.py<br/>static HTML]
        CLI[cli.py<br/>dq-check]
    end

    DB[(SQLAlchemy Engine<br/>Postgres / Snowflake / etc.)]

    YAML --> Runner
    Runner --> Registry
    Registry --> RC & NP & FR & UQ & AV & RI
    RC & NP & FR & UQ & AV & RI -- "one SQL query each" --> DB
    DB -- "aggregate result" --> RC & NP & FR & UQ & AV & RI
    RC & NP & FR & UQ & AV & RI -- CheckResult --> Runner
    Runner -- "list[CheckResult] + RunSummary" --> CLI
    Runner --> Report
    CLI -- "exit 0 / exit 1" --> Pipeline[CI job / Airflow task / cron]
```

Every check is a small, independent unit: constructed with an `Engine`, a
table name, and its own parameters; it builds exactly one SQL query via
SQLAlchemy Core and returns a `CheckResult`. The `Runner` just fans a YAML
config out into check instances and collects the results — it has no
knowledge of what any individual check does.

## Repository layout

```
dqframework/
  checks/
    base.py                   # Check ABC, CheckResult, CheckStatus
    row_count_threshold.py
    null_percentage.py
    freshness.py
    uniqueness.py
    accepted_values.py
    referential_integrity.py
  runner.py                   # YAML config -> checks -> results
  report.py                   # results -> static HTML report
  cli.py                      # `dq-check run ...`
seed/
  create_sample_tables.py     # builds a small sample warehouse with
                               # intentional data quality problems
examples/
  checks.yaml                 # a config exercising every check type
tests/
  test_*.py                   # SQLite unit tests, one file per check
  test_integration_postgres.py  # runs the full stack against real Postgres
```

## Setup

```bash
git clone <this repo>
cd data-quality-framework
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

You need a Postgres database to run the seed script and the integration
tests against. This repo defaults to
`postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/dq_framework`
(override with `--conn-string` / `DQ_TEST_POSTGRES_CONN_STRING`).

```bash
createdb dq_framework   # if it doesn't already exist

# Create + seed the sample "mini warehouse" (with intentional problems):
python seed/create_sample_tables.py

# Run the checks:
dq-check run --config examples/checks.yaml \
    --conn-string "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/dq_framework" \
    --html-report report.html

# Run the tests:
pytest -v

# Lint:
ruff check .
```

### Docker (for your own machine)

A `docker-compose.yml` and `Dockerfile` are included for a self-contained
`docker compose up` demo (Postgres + a scheduled runner container). **This
was not run in the environment this repo was built in** — that sandbox's
Docker daemon can't pull base images from any registry — so treat it as
correct-on-inspection rather than verified; it follows the same
`seed → run → sleep → repeat` shape described in "Design Notes" below. On
a machine with normal Docker Hub access:

```bash
docker compose up --build
```

## Sample Output

This is a **real, unedited terminal capture** from running the seed script
and the CLI against the local Postgres database described above (not
hand-written or touched up). The seeded data intentionally contains a mix
of problems, so the mixed PASS/FAIL result below is expected, not a bug —
see `seed/create_sample_tables.py`'s module docstring for exactly which
problems were planted and why.

```
$ python seed/create_sample_tables.py
INFO: Dropping and recreating sample tables at 127.0.0.1:5432/dq_framework
INFO: Seeded 11 customers, 5 products, 11 orders, 11 order_items
INFO: Done. Sample warehouse ready with intentional data quality issues.

$ dq-check run --config examples/checks.yaml \
    --conn-string postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/dq_framework \
    --html-report report.html

                                                        Data Quality Report
┏━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Status ┃ Table       ┃ Check                 ┃ Metric  ┃ Threshold                                                       ┃ Message                                                                                       ┃
┡━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ PASS   │ customers   │ row_count_threshold   │ 11      │ min=5, max=100000                                               │ Row count 11 within [5, 100000]                                                               │
│ FAIL   │ customers   │ null_percentage       │ 27.2727 │ max_percent=10.0                                                │ 3/11 rows (27.27%) have NULL 'email', exceeding 10.0%                                         │
│ FAIL   │ customers   │ uniqueness            │ 1       │ columns=['customer_id'], allowed_duplicates=0                   │ 1 duplicate value(s) found for ['customer_id'] (examples: [(10,)])                            │
│ FAIL   │ customers   │ freshness             │ 7320.01 │ max_staleness_minutes=60.0                                      │ 'updated_at' is 7320.0 minutes stale (most recent: 2026-08-21T17:20:28.558901+00:00),         │
│        │             │                       │         │                                                                 │ exceeding 60.0 minute limit                                                                   │
│ PASS   │ orders      │ row_count_threshold   │ 11      │ min=5, max=100000                                               │ Row count 11 within [5, 100000]                                                               │
│ FAIL   │ orders      │ accepted_values       │ 1       │ allowed_values=['pending', 'shipped', 'delivered', 'cancelled'] │ 1 row(s) in 'status' have values outside ['pending', 'shipped', 'delivered', 'cancelled']:    │
│        │             │                       │         │                                                                 │ found ['archived']                                                                            │
│ PASS   │ orders      │ freshness             │ 60.01   │ max_staleness_minutes=360.0                                     │ 'updated_at' is 60.0 minutes stale (within limit)                                             │
│ FAIL   │ orders      │ referential_integrity │ 1       │ references=customers.customer_id                                │ 1 row(s) in 'orders.customer_id' reference missing 'customers.customer_id' values: [999]      │
│ PASS   │ order_items │ row_count_threshold   │ 11      │ min=1, max=100000                                               │ Row count 11 within [1, 100000]                                                               │
│ PASS   │ order_items │ referential_integrity │ 0       │ references=products.product_id                                  │ All non-null 'product_id' values have a matching 'products.product_id'                        │
│ PASS   │ order_items │ referential_integrity │ 0       │ references=orders.order_id                                      │ All non-null 'order_id' values have a matching 'orders.order_id'                              │
│ PASS   │ products    │ uniqueness            │ 0       │ columns=['sku'], allowed_duplicates=0                           │ No duplicate values found for ['sku']                                                         │
│ PASS   │ products    │ null_percentage       │ 0.0     │ max_percent=0.0                                                 │ 0/5 rows (0.00%) have NULL 'price'                                                            │
└────────┴─────────────┴───────────────────────┴─────────┴─────────────────────────────────────────────────────────────────┴───────────────────────────────────────────────────────────────────────────────────────────────┘

QUALITY GATE FAILED (8 passed, 5 failed, 0 errors, 13 total)

HTML report written to report.html
$ echo $?
1
```

8 passed, 5 failed, 0 errors — a deliberately mixed result, not an
all-green demo. The `customers` table shows three distinct, realistic
failure modes at once (null spike, duplicate key, stale sync); `orders`
shows an orphaned foreign key and an out-of-enum status but a *healthy*
freshness check, to make the point that freshness is evaluated
independently per table, not globally. The process exits `1`, which is
what makes this usable as a gate rather than just a report.

## Design Notes

**Why SQLAlchemy Core instead of raw, dialect-specific SQL.**
Every check is built from `sqlalchemy.select`, `func`, table reflection,
and joins — never a hand-written `f"SELECT ... FROM {table}"` string. That
buys two things: (1) the exact same Python check classes run against
Postgres, Snowflake, MySQL, SQLite, etc. with zero code changes — only the
engine/connection string changes; (2) parameters (table names, column
names, thresholds) flow through SQLAlchemy's expression builders rather
than being interpolated into SQL text, which sidesteps a whole class of
SQL-injection-shaped bugs that config-driven, dynamically-parameterized
checks are otherwise prone to. The tradeoff is a small amount of
verbosity per check compared to a one-line f-string; it seems clearly
worth it for a tool meant to run untrusted-ish config against production
data.

**Why the ORM was deliberately not used.** The ORM's value is object
identity and relationship mapping across a session — nothing this
framework needs. Core's `Table`/`select()`/`func` give the same
cross-dialect portability with a much lighter mental model: a check is
"build one query, run it, look at the numbers," not "manage a session
against a mapped class." Reflection (`Table(..., autoload_with=engine)`)
is used instead of pre-declared ORM models specifically because this tool
has to work against *arbitrary* tables named in a YAML config, not a
fixed schema known at code-authoring time.

**Why each check issues exactly one query instead of pulling rows into
Python.** Every check is an aggregate query — `COUNT`, `SUM(CASE WHEN
...)`, `MAX(...)`, or a `GROUP BY ... HAVING` / anti-join — computed
entirely server-side. Nothing pulls a full table (or even a full column)
into Python. That's what makes this viable against genuinely large
production tables: a null-percentage check against a 500M-row column
costs one sequential aggregate scan (or an index-backed one, depending on
the column), not "download 500M values and count them in Python." The
`Uniqueness`, `AcceptedValues`, and `ReferentialIntegrity` checks do
return some rows (the offending ones), but only the offending set — a
healthy production table should have a duplicate/orphan/out-of-enum set
several orders of magnitude smaller than the full table, and the checks
cap how many examples they surface for the report.

**How this wires into a real pipeline.** The CLI (`dq-check run`) exits
`0` on all-pass and `1` on any FAIL/ERROR, which is the whole contract
needed to compose as a gate:
- **Airflow**: a `PythonOperator` calling `Runner(...).run()` directly
  (to inspect `RunSummary` and branch/alert programmatically), or a
  `BashOperator`/`@task.bash` calling `dq-check run ...` and letting a
  non-zero exit fail the task and page on-call through Airflow's normal
  alerting.
- **dbt**: run this *after* `dbt run`/`dbt test` as a complementary,
  broader-scope check — dbt's own `tests:` are great for per-model
  assertions defined alongside the model; this framework is more suited
  to fleet-wide, config-driven policies (e.g. "every table with an
  `updated_at` column gets a freshness check") applied uniformly across
  many tables without writing a test block per model.
- **Cron**: `dq-check run --config prod_checks.yaml --conn-string
  "$DQ_CONN_STRING" --html-report /var/www/reports/latest.html`, with the
  exit code driving alerting (e.g. wrap it and page on non-zero).
- **CI**: exactly what `.github/workflows/ci.yml` in this repo does —
  `pytest` failing the build on a broken check implementation, distinct
  from the seeded demo run intentionally exiting `1` for *data* reasons.

**What's NOT covered, on purpose, and how I'd extend it.**
- **No cross-table statistical drift detection.** There's no notion of
  "this column's distribution shifted vs. last week" — every check here
  is a static threshold against the current state of one table. Adding
  this would mean persisting `CheckResult` history (a small metadata
  table — schema included implicitly by `CheckResult.to_dict()`) and a
  new check type that compares today's `metric_value` against a rolling
  window of past runs (e.g. a z-score on row count day-over-day).
- **No ML-based anomaly detection.** Deliberately out of scope for a
  first version — thresholds are simple, auditable, and don't need a
  training set or a model-serving story. If added, it would sit as an
  *additional* check type (e.g. `AnomalyCheck` wrapping something like
  Prophet/Isolation Forest over the same persisted history above), not a
  replacement for the threshold checks — the two catch different things
  (thresholds catch known-bad states immediately; anomaly detection
  catches novel ones after it has learned "normal").
- **No column-level schema-drift detection** (a column disappearing,
  changing type). Reflection would fail loudly today (an `ERROR` result)
  rather than describing *what* changed — a dedicated `SchemaCheck` that
  diffs `Table.columns` against a stored expected schema would close
  this.
- **No parallel execution.** Checks currently run sequentially in
  `Runner.run()`. Fine at the scale demonstrated here; at 90+ tables with
  many checks each, running independent checks concurrently (e.g. a
  thread pool, since these are I/O-bound DB round trips) would be the
  first performance lever, with care taken around connection pool sizing.
- **No per-table check parallelism across engines** for a true multi-warehouse
  setup (e.g. some tables in Postgres, some in Snowflake, in one run) —
  today one `Runner` takes one `Engine`. Supporting a `{table: engine}`
  map instead of a single shared engine would be a small, natural
  extension of the current `Runner` shape.

## License

MIT — see `LICENSE`.
