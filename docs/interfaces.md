# Interfaces

## Two processes

The host keeps a native Blood worker on a private pipe. Each request and response is one bounded JSON line. One request is in flight at a time. A failed or overdue exchange closes the worker. The next request starts a clean worker. The worker plans SQL and never executes it. Only trusted host code sets roles. The host verifies passwords, codes and sessions, manages external state, executes bound SQL and serves the UI. Identical plans without submitted field values are cached per role, schema, dialect and binary timestamp. Writes containing field values are always revalidated by Blood. Restart after rebuilding. Never expose the planner itself as a network endpoint.

## Browser and REST

The development server binds to 127.0.0.1. Use the exact local address the command prints. Login uses JSON with username, password and code. All mutations require the matching Origin and JSON. After login, the page contains a CSRF meta value sent in X-CSRF on each mutation. Use the HttpOnly session cookie. Log out with POST /logout. Authentication state expires after one hour.

| Route | Methods | Purpose |
| --- | --- | --- |
| / and /admin/ | GET | Inventory, forms and activity |
| /studio/ | GET | Administrator-only editor |
| /api/product | GET, POST | List or create. Use limit up to 500 and offset |
| /api/product/{id} | GET, PUT, DELETE | Read, replace fields, or delete an empty record |
| /api/product/{id}/adjust | POST | Supply revision and signed delta |
| /api/schema and /api/openapi.json | GET | Active model, published layout and API contract |
| /api/audit | GET | Latest 30 inventory events |
| /api/studio | GET | Editor state and version list |
| /api/studio/save, /publish, /restore | POST | Version-guarded draft, publish and restore operations under /api/studio |
| /api/screen | GET | Published schema and layout plus up to 50 rows for mobile clients |
| /api/security/recovery | POST | Replace the recovery key after a fresh code |
| /api/control/status | GET | Admin provider metadata, jobs and cache counters |
| /api/control/{operation} | POST | Admin settings, models, chat, preview, add, export, import, job or result |
| /healthz | GET | Process and schema readiness |
| /events | WebSocket | Refresh events for authenticated browser writes in this process |

The web client uses the query endpoint. Filters and totals cover all matching records. Changing stock requires an adjustment. A stale revision returns 409. Reload before trying again. Only admins may delete a zero-stock row or use Studio. Studio visibility settings control presentation. They do not restrict access to the underlying data. Editors can create and update records and adjust stock. Viewers can read. User creation sets a password in a private terminal. TOTP enrollment finishes in the browser before any session is issued.

## Catalog reports

Use `GET /api/product/query?q=cable&state=low&sort=stock&direction=asc&limit=50&offset=0` or the stdio method `query`. All parameters are optional. Text search is a literal substring across text fields with the database's lowercase rules. The wildcard characters % and _ are literal. Stock states are all, low (at or below the integer reorder threshold) and empty. Sort by id or any model field. Non-unique sort values use id as a tie-breaker. Limit is 1–500, default 50. Each page is a separate read snapshot.

The response includes rows, related, totals, offset, limit and more. Aggregates include records, units, low and worth when applicable. Units and worth are **decimal integer strings** so JavaScript can use BigInt without rounding. Worth is in minor currency units. SQLite falls back to an arbitrary precision aggregate when necessary.

For trusted Python callers, `with resource.snapshot(authenticated_user) as read:` provides get(pk), latest(limit, offset) and query(**options) within one short read transaction. Keep it scoped to one request. User roles must come from verified sessions.

## Stock receipts

Use the same payload with `POST /api/product/batch/preview` and `POST /api/product/batch/apply`. Both require editor or administrator access. Preview validates without reserving inventory. Apply validates every revision again in one transaction. Direct API clients may apply without preview.

```json
{"id":5,"method":"batch.preview","params":{"request_id":"delivery-example-0001","reason":"Incoming shipment","lines":[{"id":1,"revision":1,"delta":5},{"id":2,"revision":1,"delta":3}]}}
```

The example is a stdio envelope. Use only its params object as the HTTP body. Send batch.apply with the same params to commit. Use 1–50 distinct records and a nonzero signed integer delta per row. Generate a new random request_id of 12–80 letters, digits, hyphens or underscores for each logical receipt. Keep the ID and original body on a transport error. Repeating the same applied receipt returns the original result with replayed true. Reusing a committed key with a different payload returns 409. Keys are scoped by app and user. The browser keeps a pending key only while its dialog is open. If the page closes during a request, inspect activity and balances before starting over.

## Linked records

The `--belongs-to inventory` scaffold adds a field like `{"name":"product_id","kind":"reference","target":"product","limit":999999999999999,"unique":false}`. The target is the registered model name. Migrate the parent before the child. Only initial schemas support creating a required reference. Existing rows require a separate reviewed backfill. Deletion is restricted. No automatic cascades or many-to-many relations.

The child query response includes a related map keyed by field and then parent ID. Linked rows are fetched one level deep in a batched SELECT per field, with a metadata lookup for each field. Find possible parents via `GET /api/inspection/lookup?field=product_id&q=cable` or stdio `lookup`. Apps in the same database share users, permissions and readable records.

## Backend on stdin and stdout

Run `python manage.py stdio` from a trusted process. Send one UTF-8 JSON object per line. Each response has the matching id and a result or error. Use a protected pipe, never put actual credentials on the command line or in logs. The connection holds its own session for up to 15 minutes. Input is capped at 256 KiB per line.

```json
{"id":1,"method":"login","params":{"username":"admin","password":"<private input>","code":"<fresh TOTP>"}}
{"id":2,"method":"list","params":{"limit":10}}
{"id":3,"method":"create","params":{"fields":{"name":"Pen","sku":"PN-42","price":1200,"stock":5,"reorder":2}}}
{"id":4,"method":"logout"}
```

Other methods include get, edit, delete, adjust, schema, audit, studio.read, studio.save, studio.publish and studio.restore. For mutations of existing rows include id and revision. The stdio process does not broadcast across processes. Refresh the browser after external writes.

## MCP

Use `python manage.py mcp-token` interactively after enrollment. Enter the password and a fresh TOTP. Provide the resulting temporary capability as BJ_MCP_TOKEN in the child process environment through the MCP client's secret controls. Never put it into repository configuration. Start the virtual environment's Python with the absolute path to manage.py and the argument mcp. Use the project as working directory.

The stdio JSON-RPC server implements initialization, ping, tools/list and tools/call. It exposes only list_records and low_stock. Both are read-only. Results are page objects with rows, related records, totals, offset, limit and more. Supply q, offset and limit up to 100, with an offset up to 10 million. Filtering runs before pagination. The low_stock tool assumes a stock field and a reorder threshold. An expired capability requires fresh authorization. Connecting a model can share returned data with its provider. Use fictional records.

## PostgreSQL

Default storage is .state/local.sqlite3. For PostgreSQL, provision BJ_MASTER_KEY_FILE and supply BJ_POSTGRES_DSN privately to the host and run migrate with a new, dedicated database and a least-privileged role. The role must be able to create the application tables. Use the same environment for later commands. Never point this alpha at production.

For a disposable test database only, provide a separate BJ_TEST_POSTGRES and run `python tests/postgres.py`. It creates a randomly named schema, tests migration, authentication and stock mutations, then removes that test schema.

## Query builder

Use a verified user from the active session. The following operations run in one read snapshot.

```python
from bloodjango import db
from bloodjango.service import Resources

def reorder_report(user, last_id=0):
    with Resources(db.ready()).snapshot(user) as read:
        items = read.objects.filter(stock__lte=5)
        return {
            "items": items.after(last_id).values("id", "sku", "stock").all(50),
            "totals": items.aggregate("stock", group="reorder"),
        }
```

The filter suffixes are eq, ne, gt, gte, lt, lte and in. Use order_by("-stock", "sku") for custom ordering, or after(id) for ascending ID cursors. For linked models, select_related("product_id") batches parent reads under _related. Project the reference when using values. Each call returns at most 500 rows or aggregate groups.

After stdio authentication, the same operations are available with bounded arguments.

```json
{"id":6,"method":"objects","params":{"where":{"stock__lte":5},"fields":["id","sku","stock"],"after":0,"limit":50}}
{"id":7,"method":"objects","params":{"where":{"stock__lte":5},"sum":"stock","group":"reorder"}}
{"id":8,"method":"jobs.enqueue","params":{"kind":"low_stock","params":{}}}
{"id":9,"method":"jobs.status","params":{}}
```

## Login protocol

POST /login with username and password. A pending account receives enroll, challenge, qr and recovery. Display these in memory only. POST challenge and code to the same URL to establish the session. An enrolled user receives otp when the code is empty. Send the credentials again with the code. To replace a lost authenticator, include recovery with the credentials and finish the new challenge. Only successful setup replaces the previous authenticator, recovery key and existing sessions. No native app needs to store the authenticator seed.

## Studio and AI over stdio

Authenticate as an administrator using a protected local pipe. Configure the provider in Studio. The same prompt and policy checks apply in this adapter. For OpenAI set consent to true only after confirming sharing of the prompt and schema metadata.

```json
{"id":10,"method":"assistant.models","params":{}}
{"id":11,"method":"assistant.chat","params":{"prompt":"Propose a rule rejecting stock below four","consent":false}}
{"id":12,"method":"studio.export","params":{}}
```

The assistant returns a proposal. Save and publish changes explicitly in Studio. The read-only MCP interface cannot call these methods.
