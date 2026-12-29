#!/usr/bin/env bash
# Use an isolated Compose project with no host ports or existing data.
set -euo pipefail
cd "$(dirname "$0")/.."
test ! -e .state/deploy || { echo 'Use a clean disposable checkout.'; exit 1; }
export BJ_HOST=bj.localhost
project=bjcheck$(python3 -c 'import secrets; print(secrets.token_hex(6))')
override=$(mktemp)
printf 'services:\n  web:\n    image: %s/app:test\n  worker:\n    image: %s/app:test\n' "$project" "$project" > "$override"
compose() { docker compose -p "$project" -f compose.yaml -f "$override" "$@"; }
python3 deploy/prepare.py
cleanup() {
    compose down -v
    rm -f "$override"
    python3 -c 'import shutil; shutil.rmtree(".state/deploy")'
}
trap cleanup EXIT
compose build web
compose up -d --wait postgres redis
compose run --rm --no-deps web python manage.py migrate
compose run --rm --no-deps web python -c 'import secrets;from bloodjango import auth; auth.create_user("verify","admin",secrets.token_urlsafe(24),"",-1)'
compose run --rm --no-deps web python manage.py check-deploy
compose up -d --no-deps --no-build web worker
sleep 5
compose exec -T web python - <<'PY'
import urllib.request as u
from bloodjango import db,cache,jobs
from bloodjango.service import Resources
a=Resources(db.ready())
user={"username":"verify","role":"admin"}
with u.urlopen(u.Request("http://127.0.0.1:8877/healthz",headers={"Host":"bj.localhost"}),timeout=6) as r:
 assert r.status==200 and "Strict-Transport-Security" in r.headers
print("Origin and HSTS checks passed")
cache.remote().ping()
a.act(user,"query",{})
cache._local.clear()
assert a.act(user,"query",{})["rows"]==[] and cache.stats["hits"]>0
print("Redis verified")
job=jobs.enqueue(user,"check",{})["id"]
import time
for i in range(15):
 if jobs.inspect(user,job)["status"]=="done":break
 time.sleep(1)
else: raise AssertionError("worker")
print("Worker verified")
PY
