# Batch Lineage Lab · originality ledger

**30 December 2026 · G0 · synthetic recall rehearsal**

Keep **Batch Lineage Lab** as the local descriptive title. It matches [Nand Vaghasiya’s existing repository](https://github.com/Nand-Vaghasiya/Batch-Lineage-Lab). Keep all three words visible because the shorter [BatchLine](https://batchline.com/) already describes a manufacturing product. Public naming and publication remain separate owner decisions. No name was reserved.

## What makes the exercise worth demonstrating

An investigator previews a quarantine. A clerk moves stock while the investigator reads the preview. The lineage diagram still looks correct, and the total number of affected units is unchanged. **The old quarantine would now target the wrong shelves.** The exercise should let someone provoke this error, see the server refuse it, refresh the preview and explain why the locations changed.

The following comparisons concern documented functionality. They informed the design priorities and establish no claim of invention or competitor feature gaps.

| Public search and source | Existing capability | Design decision for this exercise |
| --- | --- | --- |
| `lot numbers recall traceability` · [Odoo](https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/inventory/product_management/product_tracking/lots.html) | Lot tracking through inventory operations | Start with a suspected component and a decision to make. Keep quantity and location beside the evidence. |
| `trace inventory raw materials batch` · [Dynamics 365](https://learn.microsoft.com/en-us/dynamics365/supply-chain/inventory/trace-items-raw-materials-inventory-production-sales) | Tracing upstream suppliers and downstream use | Make two split branches rejoin. Explain both paths, count the resulting lot once, and label the conservative rule that includes an entire mixed lot. |
| `mock recall simulator mass balance` · [ITA](https://ita-cert.co.uk/mock-recall-simulator/) and [MaintenanceIQ](https://www.maintenanceiq.in/platform/traceability) | Recall drills, recovery calculations and reporting | Test the intervening transfer above. Track stock and lineage revisions separately. Recheck both during confirmation, then show the blocked shipment and reconcile dispositions against movement history. |

These are design targets. Acceptance tests and run evidence determine which behaviors work in a particular build.

## Name searches

For each row, web searches used quoted joined and spaced forms, including software and trademark terms. GitHub repository searches used the joined and hyphenated forms with `in:name`, inspecting up to five results per query. The second round follows the first round’s collisions. “No clear match” means no matching product surfaced in those results.

| Query forms | Closest result and decision |
| --- | --- |
| BatchLineageLab / Batch Lineage Lab | [GitHub slug search](https://github.com/search?q=Batch-Lineage-Lab+in%3Aname&type=repositories) returned the owner’s repository alone. Keep the full working title with the BatchLine caveat above. |
| LotSentry / Lot Sentry | [Lot Sentry](https://www.lotsentry.com/) sells surveillance equipment. Reject the identical spoken name. |
| BatchWeave / Batch Weave | [BatchWeave research system](https://huggingface.co/papers/2605.09994) and near matches [BatchWeaver](https://github.com/SEVENTEEN-TAN/BatchWeaver) and [BatchWeaver](https://github.com/Voskan/BatchWeaver). Reject. |
| TraceSpindle / Trace Spindle | No clear match. [Spindle](https://github.com/modal-labs/spindle) exists in software. “Spindle” suggests machining. Set aside. |
| RecallLedger / Recall Ledger | [Recall Ledger](https://recallledger.net/api/) publishes recall data and [GitHub](https://github.com/Sumit884-byte/RecallLedger) has an exact match. Reject. |
| LineageDock / Lineage Dock | No clear match. [Hyphenated search](https://github.com/search?q=Lineage-Dock+in%3Aname&type=repositories) also returns LineageOS Docker projects. Set aside for search ambiguity. |
| LotTrellis / Lot Trellis | No clear match. Reserve as an idea only. The graph metaphor leaves the exercise unclear. |
| BatchTrestle / Batch Trestle | No clear match. Set aside because “trestle” gives little information about the task. |
| SpliceDocket / Splice Docket | No clear match. The name suggests a legal workflow. Set aside. |
| LotRill / Lot Rill | No clear software match. Unrelated text fragments surfaced. Set aside for poor discoverability. |
| TraceBasting / Trace Basting | No clear software match. Sewing terminology distracts from stock movement. Set aside. |

The earlier planning rejection of RecallMesh stands. See [xuir268/RecallMesh](https://github.com/xuir268/RecallMesh) and [recallmesh-agentic-memory](https://github.com/antelope1992-cmyk/recallmesh-agentic-memory).

**Package registry checks.** For all eleven rows, lowercase each joined name and replace each space in the alternate form with a hyphen. HTTP GET requests for both forms at [npm](https://registry.npmjs.org/batch-lineage-lab) (`https://registry.npmjs.org/{name}`) and [PyPI](https://pypi.org/pypi/batch-lineage-lab/json) (`https://pypi.org/pypi/{name}/json`) returned 404 on all 44 lookups. The control name `requests` returned 200 on both. Scoped packages, unrelated spellings, private registries and future availability remain unchecked.

**Trademark limits.** Domain-restricted public web searches for the candidate strings on [IP India](https://www.ipindia.gov.in/pages/trade-marks/learn/search-existing-trademarks) and [Justia](https://trademarks.justia.com/) surfaced no decisive exact record. The [Indian registry](https://tmrsearch.ipindia.gov.in/tmrpublicsearch/) presented OTP and CAPTCHA steps. [WIPO](https://www.wipo.int/en/web/global-brand-database) was reviewed as a search resource only. Formal register, similarity, class and jurisdiction reviews remain open. There is no legal clearance or uniqueness guarantee.

**Provenance.** The links document public descriptions and name matches only. No third-party implementation, visual assets, sample records, page copy or layout were imported in this review. Preserve the synthetic nature of every scenario. Review code, dependencies, licenses, assets and unusual phrase matches separately against the actual release candidate.
