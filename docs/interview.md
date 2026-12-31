# Demo guide

Start the server with a fresh fixture. Sign in as Controller. Keep a second tab ready at the same address. All records represent a fictional textile mill.

## A 90-second walkthrough

**0–20 seconds.** Select YN-042. Ask why a 600 kg input affects 720 kg. Point to DY-102, then the 120 kg cotton edge into MX-201. The conservative rule covers the whole blend. The other cotton source is evidence of the mixture and is outside the downstream scope.

**20–45 seconds.** Start the drill and preview the affected sites. In the second tab transfer 1 kg of RB-301 from Depot to Mill. In the original tab confirm the hold. Point to 199 kg remaining in the depot and 1 kg newly at the mill. The total stayed put. One stock version invalidated the old decision.

**45–70 seconds.** Refresh the preview and place the hold. Try to ship MX-201. Show the rejection, then return the dispatched 160 kg into quarantine. Only stock physically held at an internal site can be disposed of.

**70–90 seconds.** Dispose of the remaining positions and close the drill, or show a previously completed case if time is short. Open Ledger and Audit. Point out the order of actions and explain how replay detects a disagreement between events and balances.

## Questions to practice

1. **Why traverse the graph with a visited set?** A split can rejoin. Summing all paths would double-count the shared descendant. An adjacency list and iterative traversal cost O(V + E) including setup. The final total comes from current positions for distinct scoped lots.
2. **Why two versions?** A transfer changes custody without changing the graph. Comparing a graph revision alone could approve the wrong shelves. The controller also checks a fresh set of lots and quantities inside the transaction.
3. **What happens when a shipment races a hold?** Both transactions lock the same workspace first. A shipment that commits first invalidates the preview. A quarantine that commits first blocks the shipment. Coarse locks simplify reasoning but reduce throughput.
4. **Is a retry always safe?** Only an identical command with the same actor and key is replayed. If the POST succeeds and the follow-up read fails, the next deliberate submission needs a new key. A browser regression checks that two intentional transfers actually move two kilograms.
5. **What did the benchmark measure?** The time to fetch ordered edges from local PostgreSQL and traverse a deterministic graph. At 50,000 synthetic lots the indexed run reached 40,000 with median times of 162.91 and 295.57 ms in two runs of 20 samples each. It excludes the browser, full recall transaction and HTTP. The interactive workspace is limited to 200 lots.
6. **What would you change before a public demo?** Replace shared local identities, isolate data and limits per visitor, expire sandboxes and test cleanup. Protect HTTPS sessions, add observability and retest the deployment. For larger graphs compare server-side subtree retrieval with fetching every edge.

Before presenting, run the tests, explain one migration and reproduce the stale preview yourself. Describe implementation and review help accurately. Avoid claims about production users, uptime or independent authorship.
