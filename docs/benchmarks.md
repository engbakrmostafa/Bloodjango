# Read benchmark

Use a separate test environment with Python 3.12 or later and a built Blood core. Install the project requirements and run

```sh
python -m pip install Django==6.1.4
python tests/compare.py
python manage.py benchmark
```

The comparison creates 10,000 synthetic products in a temporary SQLite database. Both implementations use that table and its indexes. All queries execute against the database. The script rotates execution order, discards twelve warm-up iterations per workload and checks equal results on every iteration. It reports median and p95 elapsed microseconds for each method. Run on an idle machine to reduce noise.

The first three workloads hold a read transaction open for each framework. Bloodjango's snapshot preplans the item and list queries. Django uses reusable lazy values querysets with fresh filters or slices, returning dictionaries. The report compares 50 matching records and the count, quantity and value across all low-stock products. The last workload opens and closes a database connection on both sides for each primary-key lookup.

These are narrow data access tests. They exclude HTTP, TOTP, request middleware, template rendering, sustained traffic, PostgreSQL, write performance and framework startup. Performance depends on hardware, scheduling and query shape. The separate planner test compares starting a process per uncached plan with a persistent stdio worker.
