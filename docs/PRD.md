# A rehearsal for the wrong shelf

The operator suspects indigo yarn YN-042. Which stock needs holding? At the fictional mill the 600 kg input no longer exists as loose yarn. A blended roll contains another 120 kg, so the conservative scope is **720 kg**. Include the whole blend. Count each physical balance once, even if several paths converge. A second operator can move stock during review. Catch that change even when the graph and total are unchanged. Every stage must be reproducible without external accounts. An interviewer should be able to explain the conflict, then complete the drill in a local browser.

## Acceptance and risk register

| Risk | Acceptance exercise | Evidence |
|---|---|---|
| Mistaking consumed inputs for stock | Select YN-042, trace both branches and the other parent of MX-201. Show 360 kg in the mill, 200 in the depot and 160 dispatched. | Graph/table, preview and API oracle |
| Duplicate or fabricated kg | Repeat a receipt with one key, change payload, split, merge, attempt a cycle and overdraw. Only legitimate deltas persist. | Database and domain tests |
| Holding the wrong shelves | Preview, then transfer 1 kg. Refuse the old confirmation. Refresh, confirm and race another shipment. | Browser conflict and concurrent API tests |
| Disposing stock still with a retailer | Reject early closure, unauthorized movement, oversized returns and overlapping cases. Return into hold and dispose only from a held position. | Integration and browser |
| Partial history | Fail midway, verify rollback, then compare balances against the event history across restart. Preserve old closed cases. | SQL and recovery exercise |
| Unauthorized edit | Anonymous and auditor can read only. A clerk operates stock. Only the controller can manage cases. Block alternate-workspace case IDs, unexpected input, origin and stale sessions. | API tests |
| Diagram unusable on a phone | Traverse all lot relationships by text. Read and operate controls with keyboard alone and use the drill on narrow screens. | Browser checks and manual screenshot review |

No public multiuser service. Synthetic textiles only. No medical, food or compliance decision support. No ERP, pricing, identity collection, external notifications, destructive history editor or public deployment.

## Interaction design

Open wireframes.html locally at 1440 × 900 and 390 × 844. The top bar anchors the mill and session. Start on the lineage workbench, then take a selected lot to the case desk. Keep stock operations accessible while a preview is open. The movement ledger is independent of the selected case. Read the same snapshot throughout one render. Show server conflicts in context and require a deliberate second decision on new data. Keep forms open on validation errors. Retry reads after disconnection. Use text labels alongside icons and colors. Default to a connected list on narrow screens, allow diagram scrolling and explicit scale controls.

Use Public Sans for actions and prose, IBM Plex Mono for lot codes, numbers and ledger markers. Paper and graphite with deep teal selection, a thread-like tracing line and rust warnings. Compact 4/8 px rhythm. Avoid a summary card grid. Let the geometry carry information. Desktop inspector sits beside the graph and stacks on narrow widths. Use native buttons, keyboard focus rings, live status regions and modal focus containment. No transitions necessary.
