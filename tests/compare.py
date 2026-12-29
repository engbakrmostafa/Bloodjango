"""Read microbenchmark. Run as a standalone script. Uses only a disposable database."""

import json
import os
for _key in ("BJ_ENV","BJ_MASTER_KEY","BJ_MASTER_KEY_FILE","BJ_POSTGRES_DSN_FILE","BJ_REDIS","BJ_REDIS_FILE","BJ_ORIGIN"):
    os.environ.pop(_key,None)
from pathlib import Path
import platform
import shutil
import sqlite3
from statistics import median
import sys
import tempfile
from time import perf_counter_ns

import django
from django.conf import settings

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
count = 10000
user = {"role": "viewer", "username": "bench"}


def measure(work, rounds):
    timings = {k: [] for k in work}
    for i in range(rounds + 12):
        order = list(work)
        shift = i % len(order)
        out = []
        for key in order[shift:] + order[:shift]:
            start = perf_counter_ns()
            value = work[key](i)
            elapsed = perf_counter_ns() - start
            out.append(value)
            if i >= 12:
                timings[key].append(elapsed / 1000)
        if not all(row == out[0] for row in out[1:]):
            raise AssertionError("result mismatch")
    return {
        k: [round(median(t), 2), round(sorted(t)[(95 * len(t) - 1) // 100], 2)]
        for k, t in timings.items()
    }


def run(folder):
    os.environ.pop("BJ_POSTGRES_DSN", None)
    os.environ.update(BJ_PROJECT=folder, BJ_APP="inventory")
    shutil.copytree(root / "inventory", Path(folder) / "inventory")
    from bloodjango import db, VERSION
    from bloodjango.service import Resources

    db.migrate()
    with db.connect(True) as c:
        c.db.executemany(
            "INSERT INTO record_product (sku,name,stock,reorder,price) VALUES (?,?,?,?,?)",
            ((str(i), f"Item {i}", i % 40, 3, 1200 + i) for i in range(count)),
        )
    app = Resources(db.ready())
    settings.configure(
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": db.STATE / "local.sqlite3",
            }
        },
        INSTALLED_APPS=[],
        DEBUG=False,
    )
    django.setup()
    from django.db import connection, models, transaction
    from django.db.models import Count, Sum, F

    class Product(models.Model):
        revision = models.BigIntegerField()
        sku = models.TextField(unique=True)
        name = models.TextField()
        stock = models.BigIntegerField()
        reorder = models.BigIntegerField()
        price = models.BigIntegerField()

        class Meta:
            app_label = "contrast"
            db_table = "record_product"

    values = Product.objects.values()
    latest = values.order_by("-id")
    low = latest.filter(stock__lte=F("reorder"))

    def report():
        agg = low.aggregate(
            records=Count("*"), units=Sum("stock"), worth=Sum(F("stock") * F("price"))
        )
        return list(low[:50]), agg["records"], int(agg["units"]), int(agg["worth"])

    def normalized(obj):
        t = obj["totals"]
        return obj["rows"], t["records"], int(t["units"]), int(t["worth"])

    def key(i):
        return 1 + (i * 71) % count

    def offset(i):
        return (i % 10) * 50

    results = {
        "rows": count,
        "django": django.get_version(),
        "bloodjango": VERSION,
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "os": platform.system(),
        "metric": "median and p95 in microseconds",
    }
    # Warm reports reuse a transaction on both sides. Every iteration executes SQL.
    with transaction.atomic(), app.snapshot(user) as read:
        results["warm_get"] = measure(
            {
                "django": lambda i: values.get(pk=key(i)),
                "bloodjango": lambda i: read.get(key(i)),
            },
            600,
        )
        results["warm_page_50"] = measure(
            {
                "django": lambda i: list(latest[offset(i) : offset(i) + 50]),
                "bloodjango": lambda i: read.latest(50, offset(i)),
            },
            300,
        )
        results["warm_low_report"] = measure(
            {
                "django": lambda i: report(),
                "bloodjango": lambda i: normalized(read.query(state="low")),
            },
            60,
        )
    connection.close()

    def fresh(i):
        try:
            return values.get(pk=key(i))
        finally:
            connection.close()

    results["fresh_get"] = measure(
        {"django": fresh, "bloodjango": lambda i: app.act(user, "get", {"id": key(i)})},
        200,
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(folder)
