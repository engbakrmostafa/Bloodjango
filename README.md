# Bloodjango

**An experimental, model-driven web framework with a compiled Blood core, a Python host and an English / Arabic inventory example.**

Define a resource once. Blood generates parameterized SQL plans, checks roles and validates values. The host binds the values, manages transactions and exposes the same resource to a local browser, a line-oriented stdio client and a read-only MCP client.

[Project page](https://www.bakrmostafa.com/projects/bloodjango/) · [Releases](https://github.com/engbakrmostafa/Bloodjango/releases) · [Security and limitations](SECURITY.md) · [Interfaces](docs/interfaces.md)

![Example data in the English inventory view](docs/inventory.png)

## What's new in 0.2.0

- **Query the full catalog.** Search text fields, filter stock levels, sort and page through matches. Counts, quantities and valuation use the same snapshot as the rows.
- **Post a delivery once.** Select up to 50 items, enter signed changes and a reason, then preview the balances. Confirmation applies the whole receipt or none of it. The backend recognizes retries.
- **Connect apps.** Generate required foreign keys, search for linked records in forms and load each page's related records in batches.
- **Publish English and Arabic field names.** Review a private Studio draft and watch a second authenticated tab update on publish.
- **Keep the native planner running.** The host reuses a bounded stdio worker across calls. See [reproducible Django comparisons](docs/benchmarks.md) for the measured read workloads and limits.

### Upgrade from 0.1

Stop your local server and keep a private backup of the project database. Update the source, activate your environment, run `python manage.py build`, then `python manage.py migrate` for each app, starting with the parent apps. The default inventory schema and existing users are preserved. Launch checks for an outdated build and migrates the selected app. MCP tool results now use a page object. Update clients that expected a bare array.

## Quick start

Use a private development machine with Python 3.12 or newer, SQLite 3.35 or newer, [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26) and Clang 16+. For Windows x64 also install the Windows SDK, Visual Studio C++ Build Tools and lld-link. Put the compiler tools on PATH. See the [upstream Windows instructions](https://github.com/anomalyco/blood/blob/dev/docs/windows-bootstrap.md). Windows support is experimental.

On Windows, open **Start.cmd** in a private terminal. It creates a virtual environment if missing, builds the core on first use and starts the example. On Linux x86-64, from the project root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py build
python manage.py launch
```

1. At first launch, choose a password of at least 12 characters for **admin**. Scan the private QR in the terminal using a TOTP authenticator and confirm with its current code. Keep the terminal private and close it after stopping the server. There is no shared password or default TOTP secret.
2. Open [the local app](http://127.0.0.1:8877/) and sign in with **admin**, the password and a **fresh** authenticator code. The enrollment code has already been used.
3. The sample catalog contains six fictional items. Select **Adjust stock**, enter a negative quantity for an issue or a positive one for a receipt, and check the activity feed. Prices are EGP, stored in integer piastres.
4. Open **Studio**. Rename the heading in both languages, pick a palette, choose visible columns, reorder them or hide summary cards and the activity panel. Save a private draft. Check the inventory page in a second tab before publishing, then publish and watch it update. A published version can be restored as a draft.
5. Select **عربي** to switch to the right-to-left layout. Stop the server with Ctrl+C. Rerun launch to reuse the local database.

The first launch adds example data only to an empty inventory before the first administrator is enrolled. For an empty installation, replace launch with the following.

```sh
python manage.py migrate
python manage.py createsuperuser admin
python manage.py createuser clerk --role editor
python manage.py createuser auditor --role viewer
python manage.py runserver
```

### Framework features in this alpha

| Area | Working implementation |
| --- | --- |
| Project and app commands | new, startapp, build, check, launch, runserver, test, benchmark |
| Data | One model per app, required cross-app references, SQLite and PostgreSQL, typed CRUD and additive migrations |
| Presentation | Jinja shell, form generation, English/Arabic inventory, RTL, mobile view, manifest, Studio previews |
| Authentication | Argon2id password hashes, mandatory TOTP, replay checks, throttling, expiring sessions, CSRF and origin enforcement |
| Admin | Admin, editor and viewer roles, revision checks, stock ledger, Studio revisions and restore |
| API | Session-protected REST, generated OpenAPI document, browser WebSocket refresh notifications |
| AI tools | MCP over stdio, short-lived read-only access to recent records and low stock |
| Verification | Blood tests, generated field checks, Python integration tests, optional Chromium and PostgreSQL checks, process benchmark |

### Create a second resource

Run inside the activated environment. Set the app explicitly in each new shell.

```sh
python manage.py startapp supplier
export BJ_APP=supplier
python manage.py makemigrations
python manage.py migrate
python manage.py runserver --port 8878
```

In PowerShell use `$env:BJ_APP='supplier'`. An app is a model selection, not a security boundary. One project shares user accounts across apps. Use separate projects and databases for unrelated users. To scaffold another project, run `python manage.py new ../myproject` and follow Quick start in the new directory.

Edit the app's model.json and repeat makemigrations, migrate and test. Fields support text, integer, money, reference and one stock column. The limit for text is UTF-8 bytes. Use non-reserved, lowercase SQL identifiers. Additive migrations support non-unique numeric fields with a zero default. Other schema changes require an explicit reviewed backfill. Migration files are immutable once applied. The example adds price in its second migration. Tests check that older records keep their IDs and quantities.

### Create a linked resource

After migrating inventory, create an inspection model with a required product. Run in PowerShell.

```powershell
python manage.py startapp inspection --belongs-to inventory
$env:BJ_APP = 'inspection'
python manage.py makemigrations
python manage.py migrate
python manage.py runserver --port 8878
```

In the inspection form, look up a product by name or SKU. The database rejects a nonexistent product and blocks deleting a referenced product. Stop the server and run `Remove-Item Env:BJ_APP` to return to inventory. Apps sharing a database share authentication and roles. Use a single browser app at a time on the same loopback host because cookies are shared across ports.

## Verify a checkout

```sh
python manage.py build
python manage.py test
python manage.py benchmark
python -m pip install playwright
python -m playwright install chromium --only-shell
python tests/browser.py
```

The benchmark measures 50 uncached SQL plans in each mode, comparing fresh processes with a persistent worker. See [the interfaces guide](docs/interfaces.md) for the optional PostgreSQL smoke test and protocol details.

### Scope

This is an independent Django-inspired project by Bakr Mostafa. Django and its extensions do not run on this framework. This release uses a compiled Blood planner plus Python dependencies. It is intended for local experiments with synthetic data. It has no offline write sync, hosted public demo, general relation or join builder, automatic destructive migrations, or production security certification. [Blood itself](https://github.com/anomalyco/blood) is pre-alpha.

MIT license. Contributions should include focused tests and no real credentials, project data or proprietary code.

<details>
<summary>Arabic mobile inventory</summary>

<img width="340" alt="Inventory at 390 pixels in Arabic" src="docs/arabic.png">

</details>
