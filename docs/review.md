# Independent review and regression record

Design review identified a missing blend contribution and a reversed case-desk layout. The released graph names both parents of MX-201, the table names every input and the narrow view starts with text. A stale preview compares positions and requires deliberate re-preview. The case history occupies the narrower column.

## Candidate 73661ee

The UI reviewer ran the original layout with a crossing graph. The independent QA reviewer ran 27 backend checks and reproduced the two transaction-related UI errors in Chromium. Both worked outside the implementation tree.

| Severity and surface | Reproduction and original effect | Correction and regression |
|---|---|---|
| Major · main.tsx, submit | Acknowledged transfer followed by a failed GET. Refresh and deliberately repeat. A reused key left 359 kg instead of 358 kg. | Retire the key immediately on acknowledgement. Abort a read after a 1 kg transfer and require two distinct keys and 2 kg moved. |
| Major · main.tsx and Forms.tsx | A refresh could finish underneath a disposition dialog and change the lot associated with an entered weight. | Block interaction during the read. Hold a real request open, click the original action coordinates and require no form to open. |
| Major · Explorer.tsx and main.tsx | An inspected edge persisted across session changes. Failed reads after logout could leave private data visible. | Clear the previous snapshot on acknowledged auth changes, remount by account and resolve the edge from current data. Abort the post-logout read, then retry. |
| Major · Explorer.tsx, layout | Split to AA and BB, then merge portions into CC and DD. Two quantity labels shared the point (1064, 351). | Detect coincident labels and skipped layers. Replace those controls with an explicit edge list. Inspect all four pairs by keyboard. |
| Minor · auth.py | Two transactions could issue sessions 128 and 129 before committing. | Serialize issuance with a transaction advisory lock. Race sign-ins at 127 sessions and require exactly one 429. |
| Minor · Forms.tsx | Escape did not consistently return focus. | Close the native dialog in layout cleanup. Test focus on the opener. |
| Minor · Cases.tsx and Explorer.tsx | Missing preview header associations, ambiguous zero-stock label and diagram legend under text rows. | Add accessible table roles, a remaining-stock message, training indicator and text row count. Check mobile rendering and axe. |

## Second review

A separate reviewer checked the repaired candidate 752f21e from a clean archive. Four browser tests passed, along with the focused session-limit test. A separate second-mill probe created a private split, inspected its edge and failed the read after logout. Neither the hint nor private codes remained. A deliberate delay before the 128th session committed showed the 129th waiting in PostgreSQL and returning 429 afterward. No open major or blocking finding remained in those paths.

## Carry forward

For each subsequent application, gate release on lost-response tests, user switches during failed reads, disabled mutation controls during refresh and a genuinely overlapping transaction. For graph UIs include a crossing fixture alongside the simple happy path. For any optimistic snapshot, demonstrate a change that leaves a total or apparent result unchanged. Check every action at narrow width before polishing its visual design.

The initial concurrent login test could also pass on the older candidate because password checks affected timing. Commit eb34620 adds the stronger held-transaction probe and the private-marker logout test to the standard suites. This commit changes only tests.
