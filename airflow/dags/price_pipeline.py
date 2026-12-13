"""The pipeline as an Airflow DAG: the same commands as the GitHub workflow.

It has no schedule; start it with the Trigger button. Collection tasks call the same
modules as a run by hand, so their rate limits and robots.txt checks still apply.
"""
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT = "/opt/airflow/project"
PYTHON = "/opt/airflow/venv/bin/python"
DBT = "/opt/airflow/venv/bin/dbt"

COMMANDS = {
    "scrape": f"{PYTHON} -m pipeline.scrape",
    "exchange_rates": f"{PYTHON} -m pipeline.exchange",
    "inflation_and_daily_rates": f"{PYTHON} -m pipeline.recent",
    "build_dataset": f"{PYTHON} -m pipeline.build_dataset",
    "spark_clean": f"{PYTHON} -m pipeline.spark_clean",
    "dbt_build": f"{DBT} build --project-dir dbt --profiles-dir dbt",
}

with DAG("price_pipeline", schedule=None, start_date=datetime(2026, 12, 1), catchup=False,
         max_active_runs=1, tags=["prices"]) as dag:
    tasks = {name: BashOperator(task_id=name, bash_command=command, cwd=PROJECT)
             for name, command in COMMANDS.items()}
    collect = [tasks["scrape"], tasks["exchange_rates"], tasks["inflation_and_daily_rates"]]
    collect >> tasks["build_dataset"] >> tasks["spark_clean"] >> tasks["dbt_build"]
