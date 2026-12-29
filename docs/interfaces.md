# Interfaces

## Two processes

The host starts a local native Blood process with a bounded JSON request and reads a JSON plan from stdout. Only trusted host code sets roles. The host verifies passwords, codes and sessions, manages external state, executes bound SQL and serves the UI. Identical plans without submitted field values are cached per role, schema, dialect and binary timestamp. Writes containing field values are always revalidated by Blood. Restart after rebuilding. Never expose the planner itself as a network endpoint.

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
| /events | WebSocket | Refresh events for authenticated browser writes in this process |

The web client filters and totals the displayed page. Changing stock requires an adjustment. A stale revision returns 409. Reload before trying again. Only admins may delete a zero-stock row or use Studio. Studio visibility settings control presentation. They do not restrict access to the underlying data. Editors can create and update records and adjust stock. Viewers can read. Users are enrolled in a trusted local terminal.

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

The stdio JSON-RPC server implements initialization, ping, tools/list and tools/call. It exposes only list_records and low_stock. Both are read-only and look at the latest 100 records. The low_stock tool assumes a stock field and a reorder threshold. An expired capability requires fresh authorization. Connecting a model can share returned data with its provider. Use fictional records.

## PostgreSQL

Default storage is .state/local.sqlite3. For PostgreSQL, supply BJ_POSTGRES_DSN privately to the host and run migrate with a new, dedicated database and a least-privileged role. The role must be able to create the application tables. Use the same environment for later commands. Never point this alpha at production.

For a disposable test database only, provide a separate BJ_TEST_POSTGRES and run `python tests/postgres.py`. It creates a randomly named schema, tests migration, authentication and stock mutations, then removes that test schema.
