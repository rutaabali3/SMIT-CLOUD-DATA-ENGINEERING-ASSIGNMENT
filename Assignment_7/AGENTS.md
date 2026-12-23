# Instructions for AI coding agents

Claude Code, Copilot, Cursor and Codex read this file before changing the project.
The human who opens the pull request still reviews and owns every change.

## The project
FoodRush: Kafka hot path (`apps/`), Airflow cold path (`airflow/dags/`), dbt on Snowflake
(`dbt/foodrush_dbt/`). See README.md for the diagram.

## Rules
- `fct_orders` has one row per **delivered** order. Never change that grain without saying so.
- RAW tables can contain duplicates (Kafka is at-least-once). Remove them in staging, never in RAW.
- Every new model gets tests in its `.yml` file: at least `unique` + `not_null` on its key.
- `dim_restaurant` is SCD Type 2: join on `restaurant_id` **and** the order's time between
  `valid_from` and `valid_to`.
- Airflow tasks must be safe to re-run: delete the day, then insert it.
- Never put credentials in a file. Snowflake settings come from environment variables,
  the key passphrase only from `SNOWFLAKE_KEY_PASSPHRASE`.
- Don't send customer or rider data (names, phone numbers) to an LLM.

## Before you say you're done
```bash
ruff check . && pytest -q tests
docker compose build
```
