"""Reproducible local edge fetch and recall traversal experiment."""

import argparse
import json
import math
import os
import platform
import random
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from apps.api.db import Mill
from apps.api.domain import descendants


def graph(n, seed):
    """Two independent production trees with periodic joins. No event simulation."""
    randomizer = random.Random(seed)
    edges = []
    for start, end in ((0, (n * 4) // 5), ((n * 4) // 5, n)):
        frontier = [start]
        nxt = start + 1
        while nxt < end:
            randomizer.shuffle(frontier)
            level = []
            while frontier and nxt < end:
                parent = frontier.pop()
                if frontier and randomizer.random() < 0.25:
                    edges.extend(((parent, nxt), (frontier.pop(), nxt)))
                    level.append(nxt)
                    nxt += 1
                else:
                    count = min(end - nxt, randomizer.randint(2, 4))
                    for _ in range(count):
                        edges.append((parent, nxt))
                        level.append(nxt)
                        nxt += 1
            frontier = level
    # Independent forward dynamic program over the topologically ordered pairs.
    reached = [False] * n
    reached[0] = True
    for parent, child in edges:
        if not parent < child:
            raise ValueError("Edge breaks topological order")
        reached[child] |= reached[parent]

    def lot(index):
        return f"Y-{index:06d}"

    return [(lot(p), lot(c)) for p, c in edges], {
        lot(i) for i, value in enumerate(reached) if value
    }


def hardware():
    cpu = platform.processor()
    info = Path("/proc/cpuinfo")
    if info.exists():
        cpu = next(
            (
                line.split(":", 1)[-1].strip()
                for line in info.read_text().splitlines()
                if line.startswith("model name")
            ),
            cpu,
        )
    return {
        "cpu": cpu,
        "visible_cpus": os.cpu_count(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "psycopg": psycopg.__version__,
    }


class Probe(Mill):
    """Capture the repository's exact parameterised read for EXPLAIN."""

    def query(self, sql, *args):
        self.statement = (sql, (self.tenant, *args))
        return super().query(sql, *args)


def summary(samples):
    return {
        "median_ms": round(statistics.median(samples), 4),
        "p95_ms": sorted(samples)[math.ceil(len(samples) * 0.95) - 1],
        "raw_ms": samples,
    }


def measure(mill, expected, row_count, warmup, runs):
    fetch = []
    walk = []
    total = []
    for i in range(warmup + runs):
        start = time.perf_counter_ns()
        rows = mill.edges()
        fetched = time.perf_counter_ns()
        actual = descendants("Y-000000", [(r["parent"], r["child"]) for r in rows])
        stop = time.perf_counter_ns()
        if actual != expected or row_count != len(rows):
            raise RuntimeError(
                "Traversal differs from independent topological oracle or row count"
            )
        if i >= warmup:
            fetch.append((fetched - start) / 1e6)
            walk.append((stop - fetched) / 1e6)
            total.append((stop - start) / 1e6)
        del rows, actual
    sql, params = mill.statement
    plan = mill.conn.execute(
        "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + sql, params
    ).fetchone()["QUERY PLAN"][0]
    return {
        "sql": sql,
        "fetch": summary(fetch),
        "traversal": summary(walk),
        "combined": summary(total),
        "plan": plan,
    }


def compare(connection, n, args):
    rows, expected = graph(n, args.seed)
    with connection.transaction():
        connection.execute("SET LOCAL search_path TO pg_temp,pg_catalog")
        connection.execute("""CREATE TEMP TABLE lineage_edge (
          tenant text NOT NULL, parent text NOT NULL, child text NOT NULL,
          qty bigint NOT NULL, event uuid NOT NULL DEFAULT gen_random_uuid()
        ) ON COMMIT DROP""")
        with (
            connection.cursor() as cursor,
            cursor.copy(
                "COPY pg_temp.lineage_edge(tenant,parent,child,qty) FROM STDIN"
            ) as stream,
        ):
            for parent, child in rows:
                stream.write_row(("trial", parent, child, 1))
        mill = Probe(connection, "trial")
        result = {
            "nodes": n,
            "edges": len(rows),
            "visited": len(expected),
            "oracle": "matched every invocation",
        }
        for name in ("heap", "indexed"):
            if name == "indexed":
                connection.execute(
                    "ALTER TABLE pg_temp.lineage_edge ADD PRIMARY KEY (tenant,parent,child)"
                )
            connection.execute("ANALYZE pg_temp.lineage_edge")
            result[name] = measure(mill, expected, len(rows), args.warmup, args.runs)
        return result


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 10000, 50000])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--output", type=Path, help="Save JSON instead of printing it")
    args = parser.parse_args()
    if not (
        1 <= len(args.sizes) <= 5
        and all(10 <= n <= 100000 for n in args.sizes)
        and 1 <= args.runs <= 100
        and 0 <= args.warmup <= 10
    ):
        parser.error(
            "Use 1–5 sizes of 10–100000 nodes, 1–100 iterations and 0–10 warmups"
        )
    url = os.getenv("TEST_DATABASE_URL", "")
    info = psycopg.conninfo.conninfo_to_dict(url)
    if (
        os.getenv("APP_ENV") != "test"
        or info.get("host") not in {"127.0.0.1", "localhost", "::1"}
        or {"service", "hostaddr"} & info.keys()
    ):
        parser.error(
            "Set APP_ENV=test and TEST_DATABASE_URL for a local disposable database"
        )
    report = {
        "utc": datetime.now(UTC).isoformat(),
        "environment": hardware(),
        "runs": args.runs,
        "warmup": args.warmup,
        "seed": args.seed,
    }
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as connection:
        report["environment"]["database"] = connection.execute(
            "SELECT version() AS v"
        ).fetchone()["v"]
        report["cases"] = [compare(connection, n, args) for n in args.sizes]
    content = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(content + "\n", encoding="utf-8")
    else:
        print(content)


if __name__ == "__main__":
    run()
