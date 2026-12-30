"""
UrbanCart daily sales pipeline.
Runs at 06:00 Tashkent time and loads the previous day's sales.
"""
from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow.sdk.exceptions import AirflowFailException
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.sdk import DAG, Variable, task

TIMEZONE = "Asia/Tashkent"


def _business_date(logical_date):
    #The run on 6 December loads 5 December.
    return pendulum.instance(logical_date).in_timezone(TIMEZONE).date() - timedelta(days=1)


def _landing_dir():
    return Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")


def _connect():
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    return PostgresHook(postgres_conn_id="urbancart_dw").get_conn()


def _sales_have_arrived(logical_date):
    from urbancart import files

    min_share = float(Variable.get("urbancart_min_store_share", default="0.8"))
    return files.sales_ready(_landing_dir(), _business_date(logical_date), min_share)


with DAG(
    dag_id="urbancart_daily",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 2, tz=TIMEZONE),
    end_date=pendulum.datetime(2026, 12, 15, 6, 0, tz=TIMEZONE),
    catchup=True,
    max_active_runs=1,
    default_args={"owner": "data-team", "retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["urbancart"],
) as dag:

    wait_for_sales = PythonSensor(
        task_id="wait_for_sales",
        python_callable=_sales_have_arrived,
        mode="reschedule",
        poke_interval=10 * 60,
        timeout=3 * 60 * 60,
    )

    @task
    def create_tables():
        from urbancart import warehouse

        conn = _connect()
        try:
            warehouse.create_tables(conn)
        finally:
            conn.close()

    @task
    def load_sales(logical_date=None):
        from urbancart import files, transform, warehouse

        day = _business_date(logical_date)
        landing = _landing_dir()
        expected = set(files.expected_stores(landing, day))
        catalog = transform.load_catalog(landing)
        batches = {
            store: transform.read_sales_file(path, day, catalog)
            for store, path in files.list_sales_files(landing, day).items()
            if store in expected
        }
        conn = _connect()
        try:
            warehouse.load_sales(conn, day, batches)
        finally:
            conn.close()
        
        return {
            "business_date": day.isoformat(),
            "stores": len(batches),
            "rows_loaded": sum(len(b.rows) for b in batches.values()),
        }

    @task
    def check_quality(logical_date=None):
        from urbancart import warehouse

        day = _business_date(logical_date)
        max_rate = float(Variable.get("urbancart_max_reject_rate", default="0.05"))
        conn = _connect()
        try:
            problems = warehouse.check_quality(conn, day, max_rate)
        finally:
            conn.close()
        if problems:
            
            raise AirflowFailException(f"Quality check failed for {day}: {', '.join(problems)}")

    @task
    def build_daily_summary(logical_date=None):
        from urbancart import warehouse

        conn = _connect()
        try:
            warehouse.build_daily_summary(conn, _business_date(logical_date))
        finally:
            conn.close()

    @task
    def write_report(logical_date=None):
        import json
        from pathlib import Path

        from urbancart import files, report

        day = _business_date(logical_date)
        landing = _landing_dir()
        conn = _connect()
        try:
            result = report.build_report(
                conn, day,
                files.expected_stores(landing, day),
                files.list_sales_files(landing, day),
            )
        finally:
            conn.close()
        folder = Path(Variable.get("urbancart_reports_dir", default="/opt/airflow/reports"))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{day.isoformat()}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    loaded = load_sales()
    [wait_for_sales, create_tables()] >> loaded >> check_quality() >> build_daily_summary() >> write_report()
