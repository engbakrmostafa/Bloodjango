# Bloodjango

**An experimental, model-driven web framework with a compiled Blood core, a Python host and an English / Arabic inventory example.**

Define a resource once. Blood generates parameterized SQL plans, checks roles and validates values. The host binds the values, manages transactions and exposes the same resource to a local browser, a line-oriented stdio client and a read-only MCP client.

[Project page](https://www.bakrmostafa.com/projects/bloodjango/) · [Releases](https://github.com/engbakrmostafa/Bloodjango/releases) · [Security and limitations](SECURITY.md) · [Interfaces](docs/interfaces.md)

![Example data in the English inventory view](docs/inventory.png)

## Desktop preview

[Windows, Linux and macOS packages](https://github.com/engbakrmostafa/Bloodjango/releases/tag/desktop-v0.1.1) · [Desktop setup and build instructions](desktop/README.md)

On Windows, extract **Bloodjango-Inventory-Windows-x64.zip** and run **StartDesktop.cmd** with Python installed. The smaller clients open an existing HTTPS workspace or a running local inventory server. All three use native window controls and the same server-rendered screens. The standalone clients do not start a server.

## 0.3.0 preview

- **Build a screen in Studio.** Publish an English and Arabic layout with a notice, image, video and validation rules. Transfer the design to a workspace with the same schema.
- **Ask the built-in assistant.** Connect local Ollama or configure OpenAI in Studio. Review a proposed field, rule, layout or report. The application validates and applies each supported operation.
- **Use one template on mobile.** The [Android, iOS and HarmonyOS clients](mobile/README.md) combine platform controls with the hosted inventory and Studio screens. The PWA keeps only public assets offline.
- **Run the backend.** Use chainable queries, exact grouped totals, related records, server-side cache invalidation, PostgreSQL pooling and persistent report jobs.
- **Verify the deployment.** See the [deployment guide](docs/production.md), [Django comparisons](docs/benchmarks.md) and [security boundaries](SECURITY.md). This is a preview for evaluation with synthetic data.

### Upgrade from 0.1 or 0.2

Stop the server and workers. Back up the database and private keys. Update the environment with `python -m pip install -r requirements.txt`, rebuild with `python manage.py build`, then run `python manage.py migrate` for each app, parents first. Provision the master key before migrating PostgreSQL. On SQLite, back up the generated .state/master.key separately after migration. The migration encrypts existing TOTP seeds. Enrolled users keep their existing authenticator and can create a recovery key after login. Rolling back requires restoring a matching database, key and code version.

## Quick start

Use a private development machine with Python 3.12 or newer, SQLite 3.35 or newer, [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26) and Clang 16+. For Windows x64 also install the Windows SDK, Visual Studio C++ Build Tools and lld-link. Put the compiler tools on PATH. See the [upstream Windows instructions](https://github.com/anomalyco/blood/blob/dev/docs/windows-bootstrap.md). Windows support is experimental.

For the packaged Windows x64 preview, extract the entire zip into a new folder. Python and pip are still required. The archive includes a compiled planner for the shipped source. Rebuilding requires the compiler tools above.

On Windows, open **Start.cmd** in a private terminal. It creates a virtual environment if missing, builds the core on first use and starts the example. On Linux x86-64, from the project root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py build
python manage.py launch
```

1. At launch choose a private password of at least 12 characters for **admin**. Open [the local app](http://127.0.0.1:8877/) and enter your username and password. Leave the code blank on first sign-in.
2. Scan the QR with your authenticator, save the one-time recovery key separately, check the confirmation box and enter the current six-digit code. You have five minutes. Future logins require a fresh code. If you lose the authenticator, use **Lost your authenticator?** with your password and recovery key.
3. The sample catalog contains six fictional items. Select **Adjust stock**, enter a negative quantity for an issue or a positive one for a receipt, and check the activity feed. Prices are EGP, stored in integer piastres.
4. Open **Studio**. Rename the heading in both languages, pick a palette, choose visible columns, reorder them or hide summary cards and the activity panel. Save a private draft. Check the inventory page in a second tab before publishing, then publish and watch it update. A published version can be restored as a draft.
5. Select **عربي** to switch to the right-to-left layout. Stop the server with Ctrl+C. Rerun launch to reuse the local database.

**Try the assistant.** Open Studio → Provider and model. Save Ollama or OpenAI, load the model list, choose a model and save again. Try “Reject inventory changes that leave fewer than three units.” Check the proposal, add it to the draft, save and publish. Test an adjustment and restore the previous layout when finished.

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
| AI tools | Studio proposals, model discovery, MCP over stdio with read-only inventory queries |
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

In PowerShell use `$env:BJ_APP='supplier'`. One project shares user accounts across apps. Use separate projects and databases for unrelated users. To scaffold another project, run `python manage.py new ../myproject` and follow Quick start in the new directory.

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
python tests/browser.py --linked
python tests/production.py
python tests/enrollment.py
```

The benchmark measures 50 uncached SQL plans in each mode, comparing fresh processes with a persistent worker. See [the interfaces guide](docs/interfaces.md) for the optional PostgreSQL smoke test and protocol details.

### Scope

This is an independent Django-inspired project by Bakr Mostafa. Django and its extensions do not run on this framework. This release uses a compiled Blood planner plus Python dependencies. It is intended for local experiments with synthetic data. It has no offline write sync, hosted public demo, general relation or join builder, automatic destructive migrations, or production security certification. [Blood itself](https://github.com/anomalyco/blood) is pre-alpha.

MIT license. Contributions should include focused tests and no real credentials, project data or proprietary code.

<details>
<summary>Arabic mobile inventory</summary>

<img width="340" alt="Inventory at 390 pixels in Arabic" src="docs/arabic.png">

</details>
