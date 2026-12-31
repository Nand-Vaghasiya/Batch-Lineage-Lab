# Mill data and transaction design

The drill treats every lot as a quantity of cotton textile measured in whole kilograms. A roll is a batch identifier, not a second measurement unit. Mill and depot can receive stock. Dispatch records external custody. A dispatched quantity remains traceable even though ordinary users cannot transfer or transform it again.

## Data dictionary

| Relation | Identity | Rule |
| --- | --- | --- |
| workspace | tenant | Owns separate lineage and stock versions. The workspace row serializes commands. |
| membership | tenant, username | Globally unique demo username maps to one role and one scenario. Argon2id protects the local password. |
| session_token | digest | A SHA-256 lookup digest, a separate CSRF token and a four-hour expiry refer to one membership. Login replaces the current cookie and removes its old digest. |
| lot | tenant, lot | An immutable code, display name and creation sequence. A code can never be reused within a scenario. |
| lineage_edge | tenant, parent, child | Records contributed kg and the transformation event. Both referenced lots must belong to the same workspace. |
| stock_balance | tenant, lot, location | Materialized available and held kg. Zero rows may stay in storage for historical references. |
| movement_ledger | seq | Append-only facts with source and destination bucket, quantity, event UUID, optional case and UTC timestamp. |
| recall_case | tenant, id | The selected ancestor, reason, state, ordered scope and version pair. A partial unique index enforces one open case, including drafts. |
| recall_target | tenant, case_id, lot, location | Position snapshot. Re-preview replaces all rows as a group. Migration 002 seals confirmed and terminal snapshots. |
| audit_event | seq | One immutable command record with membership, action, UTC time, event UUID and concise detail. |
| idempotency_key | tenant, username, key | Stores the fingerprint of a validated action, case and payload. The same successful request returns the same acknowledgement. A different command on that key fails. |
| mill_migration | name | Installed SQL migration and checksum, independent of scenario resets. |

The database uses composite foreign keys across tenant-owned tables. Sequence values order records independently of the wall clock. An operation's request UUID connects its movements and lineage edges to its actor in the audit log. The workspace version pair covers every balance. No independent per-position version is needed under the workspace lock.

## Reading a trace

A split consumes one input and credits two or more newly created outputs. Each edge carries the output's quantity. A merge consumes at least two distinct inputs and credits one new output. Each edge carries that input's quantity. A partial transformation leaves any unused quantity at its original lot. The sum of inputs must equal the sum of outputs.

The service only creates edges to new lots. A database trigger also requires a strictly increasing lot sequence along every edge. An iterative traversal builds parent-to-children adjacency and visits each reachable lot once. Including the initial edge scan, time and auxiliary space are O(V + E). At a merge, the full blended output is affected. Traversal never works backward to implicate unrelated remaining stock of the other parent.

With the fixture, YN-042 supplied 600 kg. Its 240 kg branch blended with 120 kg from YN-043. The other branch supplied two rolls of 200 and 160 kg. Current exposure totals **720 kg** across six lot codes, with positive balances at just three positions. Adding all edge quantities would count intermediate material twice.

## Consistency and failure model

1. A signed-in write checks the server session, CSRF token and role. It locks the workspace and takes balance row locks in lot and location order. All stock operations use this ordering. Inventory and cases in different workspaces can advance independently.
2. A successful command records the idempotency key and audit entry in the same PostgreSQL transaction. A failed validation, an overdraw or a failed audit insert rolls back every change. A repeated key with identical validated content does no further work.
3. A receipt or transformation advances both versions. A transfer, shipment, quarantine, return or disposal advances the stock version. Even an unrelated stock movement invalidates a preview, a conservative tradeoff for this bounded scenario.
4. A draft can be previewed. A preview stores both versions and every positive position in the reachable scope. A controller may refresh that preview or cancel the draft or preview. Confirmation compares the supplied versions, stored versions, current versions, recomputed scope and targets, then checks ledger reconciliation. A stale preview returns HTTP 409. Confirming a second time under another key fails.
5. Quarantine moves every scoped available quantity into held at its existing location. At dispatch this means pending return. A normal operation touching any flagged lot fails, even one with no current balance. Only a case-specific return can move held dispatch stock to held mill stock. Disposal removes internal held stock. The first disposition starts reconciliation.
6. Closure requires an empty scoped inventory, disposed kg equal to target kg and an exact full-ledger replay. Nothing returns to available stock. Closed and cancelled cases keep their historical snapshots.

GET /api/state uses one read-only repeatable-read transaction. Independent reconciliation replays all debit and credit facts by lot, location and bucket in sequence, rejecting negative intermediate balances and any final difference. The displayed history is capped at 2,000 newest movements and 2,000 newest audit entries. Reconciliation still uses the full ledger.

## Limits and recovery

A request may contain up to 16 KiB of JSON. Quantities range from 1 to 1,000,000 kg with up to 12 entries on either side of a transformation. Each workspace accepts 200 lots, 1,000 stock commands including the fixture, and 50 cases. After 1,000 preview operations an unchanged preview cannot be repeated. After 1,000 dispositions the operator can still finish by submitting entire held positions. Session count is bounded and the local login throttle limits repeated failed attempts in a single process. This design assumes a trusted, single-process localhost demonstration. There is no public write service.

Use an isolated loopback PostgreSQL database and stop the server before resetting data. Run `python -m apps.api.manage migrate` for transactional, ordered, checksummed SQL. Run `python -m apps.api.manage seed` to create the two demo workspaces once. A second seed preserves edits and credentials. Use `python -m apps.api.manage reset-demo` only to erase and recreate the demo workspaces and sessions in that database. The reset rejects unknown tenants. Both the seed and reset read DEMO_PASSWORD from the local environment.

An interrupted migration rolls back its transaction. Restore the original migration text in case of checksum drift. For an already committed schema change, restore a prior backup and matching source into a separate database or rebuild a clean fixture from the earlier release. A fixture reset cannot recover edits. Restrict database credentials to the operator. The demo trusts the local database owner and does not defend against an administrator disabling triggers or rewriting storage.
