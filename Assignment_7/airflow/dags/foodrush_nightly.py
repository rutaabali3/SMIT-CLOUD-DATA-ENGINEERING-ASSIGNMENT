"""foodrush_nightly: the cold path, once a night at 02:00.

wait_for_files -> get_payments -> load_raw -> dbt_snapshot -> dbt_build -> notify

If any step fails, everything after it is skipped, so the dashboards keep yesterday's
correct numbers instead of half-loaded ones.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.sdk import dag, task

APP = "/opt/foodrush"
PY = "/home/airflow/dbt_venv/bin/python"
DBT = f"cd {APP}/dbt/foodrush_dbt && /home/airflow/dbt_venv/bin/dbt"
# The day we load. Airflow 3 dates the 02:00 run with today, so scheduled and backfill runs load the day
# before (the run dated 8 Dec loads 7 Dec). "Trigger" has no logical_date, so it loads today.
DAY = ("{{ (dag_run.logical_date - macros.timedelta(days=1) if dag_run.run_type in ('scheduled', 'backfill')"
       " else dag_run.run_after).strftime('%Y-%m-%d') }}")


def files_arrived():
    return all(os.path.exists(f"{APP}/data/{name}") for name in ("restaurants.csv", "riders.csv"))


def say(msg):
    """Print to the task log, and to Slack too if SLACK_WEBHOOK_URL is set."""
    print(msg)
    if os.environ.get("SLACK_WEBHOOK_URL"):
        req = urllib.request.Request(os.environ["SLACK_WEBHOOK_URL"], data=json.dumps({"text": msg}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)


def alert(context):
    """Runs when a task fails for good (after its retries)."""
    say(f"FoodRush nightly FAILED at {context['task_instance'].task_id}")


@dag(
    schedule="0 2 * * *",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,
    # FOODRUSH_RETRY_MINUTES=1 in .env makes failure drills reach "failed" in about 3 minutes during class.
    default_args={"retries": 3, "retry_delay": timedelta(minutes=int(os.environ.get("FOODRUSH_RETRY_MINUTES", "10"))),
                  "on_failure_callback": alert},
    tags=["foodrush"],
)
def foodrush_nightly():
    wait_for_files = PythonSensor(task_id="wait_for_files", python_callable=files_arrived,
                                  poke_interval=60, timeout=60 * 60, mode="reschedule")
    get_payments = BashOperator(task_id="get_payments", bash_command=f"{PY} {APP}/apps/cold_path.py get_payments {DAY}")
    load_raw = BashOperator(task_id="load_raw", bash_command=f"{PY} {APP}/apps/cold_path.py load_raw {DAY}")
    load_reviews = BashOperator(task_id="load_reviews", bash_command=f"{PY} {APP}/apps/cold_path.py load_reviews {DAY}")
    dbt_snapshot = BashOperator(task_id="dbt_snapshot", bash_command=f"{DBT} snapshot")
    dbt_build = BashOperator(task_id="dbt_build", bash_command=f"{DBT} build")

    @task
    def notify(day: str):
        say(f"FoodRush nightly done for {day}: RAW loaded, marts rebuilt, all tests passed")

    wait_for_files >> get_payments >> load_raw >> load_reviews >> dbt_snapshot >> dbt_build >> notify(DAY)


foodrush_nightly()
