# Runner image: installs dqframework and its dependencies so it can be
# scheduled (via the "runner" service in docker-compose.yml, an Airflow
# task, a cron job, etc.) to execute checks on a recurring basis.
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENTRYPOINT ["python", "-m", "dqframework.cli"]
CMD ["run", "--config", "examples/checks.yaml", "--conn-string", "postgresql+psycopg2://postgres:postgres@postgres:5432/dq_framework", "--html-report", "/reports/report.html"]
