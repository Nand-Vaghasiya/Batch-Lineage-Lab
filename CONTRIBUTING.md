# Working on a drill

Keep all examples synthetic and every dependency local at runtime. Start with the failing business rule. For stock changes, add a test of the database transaction and an independent ledger comparison. For a new action, document its permitted roles, states, request cap and replay behavior in docs/contract.md. Cover keyboard access and a failed request in the browser. Never edit an installed migration. Append a numbered migration and verify clean install, interrupted install and the existing upgrade path.

Use the setup in README.md. Run check, test, e2e, bench and audit sequentially. Compare affected sets before comparing elapsed time. Update the notice inventory on dependency changes with the project environment's Python and `tools/scan.py --inventory`. Review any new license manually. Inspect the diff for credentials and private data before sharing. No automatic deployment or free-tier account is required.
