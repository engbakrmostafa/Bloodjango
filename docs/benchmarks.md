# Read benchmark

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
