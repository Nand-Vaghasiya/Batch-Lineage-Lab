# Batch Lineage Lab

A synthetic textile recall drill. A mill receives 600 kg of suspect indigo yarn. Why must a controller account for 720 kg? And if one kilogram moves between shelves during review, why should an unchanged total invalidate the hold?

![Lineage diagram tracing the full blend](docs/evidence/lineage-1440.png)

The blend includes 120 kg from a separate cotton lot. The drill counts a mixed lot in full, traces descendants once and compares the actual positions against the preview inside a locked transaction. The operator can move stock in a second tab to test the decision.

**Local training software only.** Use fictional records. No safety, compliance, production or public service claims. This package runs on the owner's machine without cloud credentials. The app runs locally and has no hosted deployment.

## Run locally

Use Python 3.12, Node 24 with npm 11 and a dedicated PostgreSQL 16 database. Choose the native database path or Docker Compose v2 for the database. Dependency installation requires network access. The running app uses local assets only. Run all commands from the unpacked directory containing this file.

1. Run `python lab.py bootstrap`. This installs pinned dependencies, builds the React client and generates a private .env file. Use `python3` on Unix or `py -3.12` on Windows as appropriate.
2. For Compose, run `python lab.py db`. This starts a loopback database on port 55432. **For native PostgreSQL instead**, create two empty local databases named mill and mill_test with a dedicated owner. In .env set DATABASE_URL and TEST_DATABASE_URL to their respective PostgreSQL URLs using 127.0.0.1 and your port. Use URL-encoded credentials. Keep them out of source control. Shell variables take precedence over .env.
3. Run `python lab.py up` and open [127.0.0.1:8000](http://127.0.0.1:8000). Startup migrates the schema and seeds missing workspaces without erasing existing work. Read the generated DEMO_PASSWORD locally in .env. Sign in as **Controller** to run a drill. The initial view permits inspection only.
4. Stop the server with Ctrl+C. If using Compose, run `python lab.py down` to stop the database and retain its volume. Keep the original .env for the next startup. An existing workspace keeps its original password hash.

The clerk can receive, split, merge, transfer and ship. The controller also investigates and manages cases. The auditor reads only. The second mill has a separate controller named other. These are shared-password training roles on a trusted machine. Never expose the server or database externally.

## Try the incident

1. Inspect YN-042. Follow the 240 kg edge to DY-102, then inspect the other 120 kg input to MX-201. Select YN-042 again. Confirm that the depot holds 200 kg, the mill 360 kg and dispatch 160 kg.
2. Start a recall drill, enter a reason and preview the impact. Keep this tab open.
3. Open a second tab in the same browser. Under **Record stock**, transfer 1 kg of RB-301 from Depot to Mill. In the first tab attempt to confirm. Review the changed shelf quantities, then refresh the preview and place the hold.
4. Try shipping MX-201 from Mill. The server refuses. Return the dispatched position to the mill. Record disposal for every held position, then close the drill. Review the audit and reload to verify persistence.
5. For a fresh split and merge, receive 60 kg as CT-10, split to CT-11 and CT-12 at 30 kg each, then merge those into CT-13 at 60 kg. Inspect the first lot. The two paths reach one 60 kg balance.

[Case conflict](docs/evidence/stale.png) · [Phone](docs/evidence/lineage-390.png) · [Interview walkthrough](docs/interview.md) · [Testing and limitations](docs/verification.md)

## Commands

All targets are also available as `make TARGET`. Use a separate, empty **disposable** loopback TEST_DATABASE_URL ending in _test. The integration and browser suites reset that database. Run them sequentially. For Chromium installation run `cd apps/web`, then `npx playwright install chromium`, then return to the project root. A compatible locally installed browser can be selected with CHROMIUM_PATH.

| Command | Effect |
|---|---|
| `python lab.py check` | Ruff, ESLint, TypeScript, production build, credential patterns and license inventory checks |
| `python lab.py test` | PostgreSQL integration, property, rollback and concurrency tests with statement coverage |
| `python lab.py e2e` | Fresh test seed, temporary API at port 8017, Playwright and axe. Set EVIDENCE_DIR to an absolute output directory for screenshots. |
| `python lab.py bench` | Run the fixed-seed experiment into bench-local.json. [Read the methodology and sample](bench/README.md). |
| `python lab.py audit` | Query npm and pip advisory data for the pinned packages |
| `python lab.py build` | Rebuild the web assets after editing the UI. Restart the server afterward. |
| `python lab.py migrate` / `python lab.py seed` | Install new migrations or seed missing workspaces explicitly |
| `python lab.py reset-demo` | **Erases demo history, sessions and edits.** Stop the server first. Use only on the dedicated local fixture. |

## How it works

The same-origin React and TypeScript interface calls a FastAPI service. PostgreSQL stores immutable material movements and case events alongside derived balances. A depth-first search tracks visited lot codes. Version checks protect the window between preview and confirmation. The API locks a single workspace first, then stock rows in a fixed order. This keeps simultaneous commands understandable at the cost of write concurrency. A separate replay checks that the materialized positions agree with the ledger.

Read [the requirements](docs/PRD.md), [wireframes](docs/wireframes.html), [commands and response shapes](docs/contract.md), [schema, state transitions and recovery](docs/schema.md), [threat model](docs/threat-model.md) and [originality ledger](docs/originality.md). The running server exposes [OpenAPI](http://127.0.0.1:8000/api/openapi.json), [liveness](http://127.0.0.1:8000/api/health) and [readiness](http://127.0.0.1:8000/api/ready). The interface caps scenarios at 200 lots. The graph benchmark uses isolated temporary data outside that limit.

## Troubleshooting

- If the browser reports an origin error, use the exact host and port above. Clear stale shell overrides. Check PostgreSQL connectivity and the readiness endpoint if startup fails.
- If the database is running but login fails, check the original DEMO_PASSWORD. Regenerating .env does not rotate existing credentials. Recovery options are in [the runbook](docs/schema.md#limits-and-recovery).
- If a preview expires, inspect the new positions before confirming again. A transfer unrelated to the selected root also invalidates the preview in this bounded edition.
- If the diagram becomes dense, use Table for all named inputs and outputs. Keyboard users can navigate controls with Tab, select with Enter and dismiss dialogs with Escape.

Original application files are licensed under [MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) and [contribution checks](CONTRIBUTING.md).
