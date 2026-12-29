# Authenticated inventory reads · 0.3.0

The [HTTP harness](../tests/load.py) checks each response against a reference computed from 10,000 synthetic products. Four requests out of five fetch one item. Every fifth request fetches the first 50 low-stock rows and totals. Each test runs both implementations sequentially with the same pre-authenticated session, loopback client, data and PostgreSQL server. There were zero recorded errors or mismatches in every row below. [Raw timings](http-results.json) include p50, p95 and p99.

| Host | Clients | Requests per framework | Report cache | Bloodjango req/s | Django req/s | Bloodjango p95 ms | Django p95 ms |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| WIN11-DEV | 32 | 1,024 | Off | 88.8 | 77.8 | 450.33 | 520.31 |
| Hosted Windows | 128 | 3,072 | Off | 759.1 | 356.2 | 182.74 | 398.78 |
| Hosted Linux A | 128 | 3,072 | Off | 813.4 | 452.0 | 173.43 | 335.29 |
| Hosted Linux A | 128 | 3,072 | On | 925.0 | 542.1 | 148.99 | 362.40 |
| Hosted Linux B | 128 | 3,072 | Off | 565.1 | 302.4 | 236.71 | 470.53 |
| Hosted Linux B | 128 | 3,072 | On | 602.0 | 340.6 | 221.56 | 505.48 |

Compare the two columns within each row. The machines, Python versions, database versions and contention differ. Even on two Linux runners, uncached Bloodjango throughput ranged from 565.1 to 813.4 req/s. The 128-client attempt on WIN11-DEV has no verified result and is excluded. The hosted Windows run used Python 3.14.11 with native PostgreSQL 17.12. WIN11-DEV used Python 3.14.6 and a Docker PostgreSQL 16 instance. Linux used Python 3.12.16 and Docker PostgreSQL 16. See [hosted Windows](https://github.com/engbakrmostafa/Bloodjango/actions/runs/52459354354/job/162284230374), [Linux A](https://github.com/engbakrmostafa/Bloodjango/actions/runs/52458553410/job/162281608505) and [Linux B](https://github.com/engbakrmostafa/Bloodjango/actions/runs/52458828825/job/162282514501) job history.

Bloodjango uses aiohttp and its own data layer. The Django 6.1.4 baseline uses a synchronous ORM view on ASGI with Uvicorn. Both use the same session verification and, for cached reports, the same in-process cache helper. The harness warms each engine with two requests per client before timing. The hosted uncached runs start with Django. The cached runs and local Windows run start with Bloodjango. Login, Redis latency, concurrent writes, external networking, TLS and multi-instance scaling are outside this workload. The numbers describe these two implementations on a short read test. They cannot establish general framework superiority or a production SLA.

## Reproduce

After building the core, run in the activated environment with Docker available. For the hosted Windows variant replace --postgres with --local-postgres and put initdb and pg_ctl on PATH. The harness creates its own temporary database, rejects external targets and clears existing Bloodjango connection settings.

```sh
python -m pip install Django==6.1.4 uvicorn
python tests/load.py --postgres --clients 32 --requests 1024
python tests/load.py --postgres --clients 128 --requests 3072 --reverse
python tests/load.py --postgres --clients 128 --requests 3072 --cached
```

## Historical microbenchmarks


## Results for v0.2.0

Tested the same four reads against Django 6.1.4 using 10,000 products on each system. Timings are in microseconds. Lower is better. Each figure is the median of three independent runs of the script, calculated separately for the per-run median and p95. The ratio divides Django's median by Bloodjango's median. [Per-run data](results.json).

The warm lookup reuses a preplanned SQL statement. The Django ORM builds the individual filtered query on each call. The comparison measures these two API paths. It does not isolate the speed of the Blood language or establish overall framework performance.

### Windows · Python 3.14.6 · SQLite 3.50.4

| Workload | Bloodjango median | Django median | Bloodjango p95 | Django p95 | Ratio |
|---|---:|---:|---:|---:|---:|
| Lookup by ID, warm | 46.85 | 476.65 | 107.50 | 1135.90 | 10.17× |
| 50 rows, warm | 266.25 | 765.25 | 832.60 | 1539.90 | 2.87× |
| Low-stock report, warm | 1041.65 | 2292.95 | 1589.50 | 3990.30 | 2.20× |
| Lookup by ID, new connection | 2206.65 | 2938.20 | 3618.70 | 4930.10 | 1.33× |

### Linux · Python 3.12.3 · SQLite 3.45.1

| Workload | Bloodjango median | Django median | Bloodjango p95 | Django p95 | Ratio |
|---|---:|---:|---:|---:|---:|
| Lookup by ID, warm | 25.21 | 450.18 | 47.15 | 683.89 | 17.86× |
| 50 rows, warm | 174.00 | 404.99 | 244.69 | 602.73 | 2.33× |
| Low-stock report, warm | 535.16 | 1371.68 | 562.39 | 1420.52 | 2.56× |
| Lookup by ID, new connection | 399.87 | 747.38 | 560.49 | 1058.59 | 1.87× |

The script records 600 lookups, 300 pages, 60 reports and 200 fresh lookups per implementation per run. The benchmark exercises real database reads but the query choices are limited. A different dataset, a hand-tuned Django query, a persistent connection pool or a different query mix can change the outcome.

## Reproduce the comparison

Use a separate test environment with Python 3.12 or later and a built Blood core. Install the project requirements and run

```sh
python -m pip install Django==6.1.4
python tests/compare.py
python manage.py benchmark
```

The comparison creates 10,000 synthetic products in a temporary SQLite database. Both implementations use that table and its indexes. All queries execute against the database. The script rotates execution order, discards twelve warm-up iterations per workload and checks equal results on every iteration. It reports median and p95 elapsed microseconds for each method. Run on an idle machine to reduce noise.

The first three workloads hold a read transaction open for each framework. Bloodjango's snapshot preplans the item and list queries. Django uses reusable lazy values querysets with fresh filters or slices, returning dictionaries. The report compares 50 matching records and the count, quantity and value across all low-stock products. The last workload opens and closes a database connection on both sides for each primary-key lookup.

These are narrow data access tests. They exclude HTTP, TOTP, request middleware, template rendering, sustained traffic, PostgreSQL, write performance and framework startup. Performance depends on hardware, scheduling and query shape. The separate planner test compares starting a process per uncached plan with a persistent stdio worker.
