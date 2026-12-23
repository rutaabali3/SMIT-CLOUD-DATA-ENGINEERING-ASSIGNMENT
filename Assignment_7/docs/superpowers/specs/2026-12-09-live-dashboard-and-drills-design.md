# Live dashboard and failure drills: design

Date: 2026-12-09. Status: approved for build (2026-12-09); updated after the builder check.

## Intent

FoodRush is a teaching project (the revision class: "one business, every tool"). The instructor wants to
**show the class data flowing through the platform live**, then **break things on purpose** and let the
students watch which tool notices and how the platform recovers. Today the only live view is the text
printout of `apps/ops_dashboard.py`, and most failures need hand-editing files, or have no switch at all.

Success: on a projector, the instructor runs one command per failure, presses Refresh on one web page, and
the effect is obvious to a student at the back of the room. Turning the failure off returns everything to
normal, with nothing left broken in the project.

## Goals

1. A web dashboard at **http://localhost:8090**, plain HTML, with a **Refresh** button.
2. It shows both paths of slide 7: the **hot path** (Kafka, seconds) and the **cold path**
   (Airflow + Snowflake, nightly).
3. A drill script that turns each failure **on** and **off** with one command.
4. Each drill has a visible signal on the dashboard (see the table under "Drills").

## Non-goals

- Logins, users or hosting anywhere other than the laptop.
- Charts from a library or history across restarts. Numbers, small HTML bars and tables are enough.
- The "broken dbt model in a pull request" drill (slide 24, row 4). It needs GitHub; the README's CI demo covers it.
- Replacing `ops_dashboard.py`. The terminal dashboard stays for the Kafka class.

## Anti-goals (a failure even if it works)

- The dashboard keeps the Snowflake warehouse awake. Snowflake is queried **only when the instructor presses
  "Refresh warehouse"**, never on a timer.
- A drill leaves the project broken. After `off`, `git diff` shows no change and every container is back to normal.
- Customer or rider names or phone numbers appear on the page. Counts and city totals only.
- Credentials in a file. Snowflake settings come from the same environment variables as the sink.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | New `dashboard` container: a small stdlib Python server serving one HTML page plus JSON, reading Kafka (its own consumer group), Snowflake (on button press) and the Airflow REST API | One more container; the only option that shows both paths, and the warehouse is where most drills land |
| B | Add a web page to `ops_dashboard.py` | One fewer container, but that container has no Snowflake access, so only the hot path would show |
| C | Browser talks to Snowflake directly | Puts the private key in a web page. Ruled out. |

The instructor picked **A**.

## Design

### The `dashboard` service

- New files `apps/dashboard.py` (server) and `apps/dashboard.html` (page). Same `apps` image and
  `requirements.txt`: **no new dependencies** (stdlib `http.server`, `kafka-python`, `snowflake-connector-python`).
- New `docker-compose.yml` service `dashboard`, port **8090**, with the Snowflake env and key mount like
  `snowflake-sink`. It is in the **default** profile so it starts with `scripts/start.sh`. Without Snowflake
  settings the warehouse panel says "Snowflake not connected" and the rest still works.
- Kafka: a background thread consumes `food-orders`, `order-status` and `rider-locations` as consumer group
  **`web-dashboard`**, `auto_offset_reset="latest"`, and keeps counters in memory. That makes three groups
  reading the same topics, which the consumer-groups demo can point at.
- Snowflake: reuses `apps/snowflake_conn.connect()`. Queries run only on `GET /api/warehouse`.
- Airflow: `GET http://airflow:8080/api/v2/dags/foodrush_nightly/dagRuns?limit=1&order_by=-run_after`, then that
  run's task instances. Checked: this works without a token on this setup (`SIMPLE_AUTH_MANAGER_ALL_ADMINS`).
- Consumer lag: `kafka-python`'s `KafkaAdminClient.list_consumer_group_offsets` compared with the topics' end
  offsets, for every group (`ops-dashboard`, `snowflake-sink`, `web-dashboard`).

### Endpoints

| Path | Returns | Cost |
|---|---|---|
| `GET /` | the HTML page | free |
| `GET /api/live` | hot-path counters, consumer lag, payments API up/down, latest DAG run with task states | free |
| `GET /api/warehouse` | Snowflake numbers (below) | wakes the warehouse |

### What the page shows

Top bar: **Refresh** button (calls `/api/live`), an **Auto 5 s** toggle (off by default, my call: lets the
instructor leave it running during a drill), and the time of the last refresh.

1. **Live orders (Kafka).** Per city: placed, delivered, rejected, late, all since the dashboard started; plus
   orders in the last 60 seconds (the "Eid surge" signal) and the number of riders sending GPS.
2. **Pipes.** Consumer lag per group as a bar each, and the payments API's state.
3. **Nightly run (Airflow).** The latest run's six tasks as a row of boxes coloured by state
   (success, running, up_for_retry, failed, skipped, upstream_failed), with run time and type.
4. **Warehouse (Snowflake)**, filled only by **Refresh warehouse**, showing when it was last fetched:
   - rows in `FOODRUSH_RAW.FOOD_ORDERS` vs distinct `order_id` vs rows in `FOODRUSH_STAGING.STG_ORDERS`
     (the duplicates signal);
   - the newest `loaded_at` in RAW, with "x minutes ago" (the "sink is down" signal);
   - from `FOODRUSH_MARTS.FCT_ORDERS`: delivered orders, food revenue, commission and late % per city,
     and the newest order date in the marts (the "marts kept yesterday's data" signal).

### Drills: `scripts/drill.sh <name> on|off` and `scripts/drill.sh reset`

| Drill | `on` does | Dashboard shows | `off` does |
|---|---|---|---|
| `surge` (Eid night) | restarts the simulator with `ORDERS_PER_SECOND=5` | orders in the last 60 s jump about 10x; `snowflake-sink` lag blips | back to `0.5` |
| `sink-down` | `docker compose stop snowflake-sink` | sink lag climbs; RAW "last loaded" goes stale | starts it; lag drains to 0 and nothing is lost |
| `duplicates` (app bug sends every order twice) | restarts the simulator with `DUPLICATE_ORDERS=1`: each `food-orders` event is sent twice | RAW rows grow faster than distinct order_ids; STAGING matches the distinct count, so the dashboard shows dbt removing them | back to `0` |
| `payments-down` | puts the payments API in outage mode (a flag file in its volume), then triggers the nightly DAG | payments API down; `get_payments` goes to up_for_retry | clears the flag; the next retry succeeds |
| `bad-data` (negative delivery fee) | changes `stg_orders.sql` to flip the fee's sign, then triggers the nightly DAG | `dbt_build` fails on the staging test, `fct_orders` is skipped, "marts last rebuilt" doesn't move | restores the file (`git diff` clean) and re-runs the DAG so the staging view is clean again |

`reset` turns every drill off. The script prints what it did and what to look at on the dashboard.
`surge` and `duplicates` both restart the simulator; each keeps the other's current setting (read from the
running container), so they can be on together.

Changes after the builder check (instructor approved the build; these are the builder's calls):

- **The negative-fee test moves to `stg_orders`.** `dbt build` materialises a model before testing it, so a test on
  `fct_orders` fails only after the bad table is published. Testing staging stops the bad data before the marts are
  built. That's also the answer to slide 26, question 3. The README demo is updated to edit `stg_orders.sql`.
- **The payments API gets an outage mode** instead of being stopped. While the flag file exists, `GET /payments` and
  `/health` return 503, but `POST /payments` still saves, so no payment is lost during the drill.
- **No "active drills" line** on the page: the dashboard can't see what `drill.sh` changed, and each drill has its own signal.
- **Live counters show both** raw `food-orders` events and distinct orders in the last 60 s, so `duplicates` doesn't look like `surge`.

Supporting changes:

- `apps/simulator.py`: read `DUPLICATE_ORDERS` (default `0`); when `1`, send each `food-orders` event twice
  (same key and value). `docker-compose.yml` passes it like `ORDERS_PER_SECOND`.
- **Retry delay for class.** `retry_delay=10 min` means a failing drill takes 30 minutes to reach "failed". The DAG
  reads `FOODRUSH_RETRY_MINUTES` (default `10`; compose passes it through), and `.env.example` documents setting
  it to `1` for class. With `1`, `payments-down` and `bad-data` reach `failed` in about 3 minutes.

### Deviation from the deck (to tell the class)

Slide 24 says "an app bug sends every order twice: the unique test on order_id fails". In this build,
`stg_orders` removes duplicates by `order_id` before the test runs, so the test passes and the marts stay
correct. The `duplicates` drill teaches that version: Kafka is at least once, and dbt staging absorbs it. The
"a test blocks bad data" story is the `bad-data` drill.

## Constraints

- Windows + Git Bash; scripts use `MSYS_NO_PATHCONV=1` like `scripts/status.sh`.
- The `apps` image is shared; the dashboard must not need Snowflake to start.
- AGENTS.md rules: no credentials in files, no customer or rider names to an LLM (none involved), aggregates only.
- Done means: `ruff check . && pytest -q tests`, `docker compose build`, and every drill run on and off once live.

## Left to the builder

- Page styling and layout (keep it projector-readable: large numbers, high contrast).
- Exact SQL text, in-memory counter structure, and threading details.
- One small `pytest` for any pure logic pulled out of `dashboard.py` (for example, the lag calculation).
- README: a "Live dashboard and drills" section; runbook artifact updated afterwards.
