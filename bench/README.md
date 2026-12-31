# How much does it cost to trace an affected lot?

The recall service reads a tenant's edges in parent and child order and constructs an adjacency list for each preview and confirmation. This benchmark measures that read and traversal together, then separates the costs. It excludes the HTTP layer, session verification, mutations, stock lookup and visual rendering. The app keeps its 200-lot scenario cap. Large synthetic graphs are a scaling experiment for this code path.

## Reproduce

From the repository root in the project virtual environment, set `APP_ENV=test` and `TEST_DATABASE_URL` to a disposable loopback PostgreSQL database with permission to create temporary tables. Use the same credentials and server as the integration tests.

```sh
python -m bench.run --output /tmp/lineage-bench.json
python -m bench.run --sizes 1000 --seed 42 --warmup 1 --runs 3
```

The second command prints a smoke run. Each size builds a fresh connection-local table in a transaction, dropped at commit. No migration or application seed is needed. A fixed seed generates two disconnected production trees with two to four outputs per split and occasional two-input joins. The first root reaches 80% of the lots. All weights are placeholders of 1 kg because this experiment isolates graph structure. Quantity conservation is tested separately through the API.

For each size the experiment calls the real `Mill.edges()` and `descendants()` first on an unindexed heap and then on the same table after adding the app's composite primary key `(tenant, parent, child)`. It runs ANALYZE after each setup. Every trial must return the expected row count and the same descendant set as an independent forward pass in topological order. Fetch includes local PostgreSQL, transport and psycopg dictionary decoding. Traversal includes building the edge tuples, adjacency list and visited set. The combined sample uses one elapsed interval per call. Reported medians use the middle pair and p95 uses nearest rank.

## Measured on 30 December 2026

The [raw samples and query plans](results.json) record PostgreSQL 16.2, Python 3.12.16, psycopg 3.3.11 and a shared Linux x86-64 runtime reporting Intel Xeon Platinum 8573C with nine visible logical CPUs. Each row has three untimed warmups and 20 measured iterations, seed 42. All times below are milliseconds, shown as median / p95.

| Lots | Edges | Lots reached | Index available | Chosen plan | Fetch | Traverse | Combined |
| ---: | ---: | ---: | :--- | :--- | ---: | ---: | ---: |
| 1,000 | 1,112 | 800 | No | Scan + sort | 1.74 / 6.19 | 0.42 / 1.17 | 2.33 / 6.83 |
| 1,000 | 1,112 | 800 | Yes | Scan + sort | 1.75 / 2.56 | 0.53 / 1.88 | 2.55 / 3.94 |
| 10,000 | 11,029 | 8,000 | No | Scan + sort | 16.98 / 34.30 | 8.27 / 25.42 | 27.46 / 52.52 |
| 10,000 | 11,029 | 8,000 | Yes | Index scan | 11.52 / 24.60 | 6.85 / 26.74 | 19.73 / 42.20 |
| 50,000 | 55,056 | 40,000 | No | Scan + sort | 93.68 / 128.17 | 83.22 / 118.14 | 178.10 / 248.19 |
| 50,000 | 55,056 | 40,000 | Yes | Index scan | 77.31 / 127.17 | 82.70 / 120.42 | 162.91 / 231.13 |

At 1,000 lots the planner still preferred a scan and sort. At 50,000 lots it used the primary key to supply ordered rows, removing the explicit sort. Retain this key for uniqueness and ordering. A second, redundant index has little justification. Both the Python traversal and full edge fetch remain material costs. Before raising the app limit, compare a recursive SQL query against this baseline for small affected subtrees.

Use the sample as a diagnostic baseline. The heap ran first and the machine was shared. Planner choices, caching, garbage collection and competing work vary between runs. Investigate a repeated doubling of median combined time on comparable hardware before accepting a change. CI checks the oracle independently of machine speed.

## Clean checkout recheck

A [second run](recheck.json) used the same seed and sizes during other local validation work. At 50,000 lots the indexed combined median was **295.57 ms**, p95 **550.21 ms**. The fetch median moved from 77.31 to 202.71 ms. Median traversal changed from 82.71 to 85.61 ms. Both runs reached the same 40,000 lots on every trial. The timing difference is concentrated in the fetch, and the shared runtime does not isolate its cause. Use both samples when discussing latency. Neither establishes a production service level or a guaranteed index speedup.
