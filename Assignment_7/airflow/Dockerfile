# Airflow + dbt. dbt lives in its own virtualenv so its packages never fight Airflow's.
FROM apache/airflow:3.3.2
RUN python -m venv /home/airflow/dbt_venv \
 && /home/airflow/dbt_venv/bin/pip install --no-cache-dir dbt-core==1.12.8 dbt-snowflake==1.12.6
