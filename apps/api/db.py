"""PostgreSQL boundary. Every query on scenario data scopes first by tenant."""

import os
from collections import defaultdict
from urllib.parse import urlsplit

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from .domain import Conflict, Missing

LOCATIONS = ["MILL", "DEPOT", "DISPATCH"]


def setting():
    env = os.getenv("APP_ENV")
    if env not in ("local", "test"):
        raise RuntimeError(
            "Set APP_ENV to local or test. This demo has no public write mode."
        )
    return env


def origin():
    raw = os.environ["APP_ORIGIN"]
    value = urlsplit(raw)
    allowed = {"127.0.0.1", "localhost", "::1"}
    if setting() == "test":
        allowed.add("testserver")
    if (
        value.scheme not in ("http", "https")
        or value.hostname not in allowed
        or value.username
        or value.path
        or value.query
        or value.fragment
    ):
        raise RuntimeError("Use a loopback APP_ORIGIN without path or trailing slash.")
    return raw


def connect():
    setting()
    dsn = os.environ["DATABASE_URL"]
    params = conninfo_to_dict(dsn)
    if (
        params.get("host") not in {"localhost", "127.0.0.1", "::1"}
        or "hostaddr" in params
        or "service" in params
        or os.getenv("PGHOSTADDR")
        or os.getenv("PGSERVICE")
    ):
        raise RuntimeError("Use an isolated local PostgreSQL database.")
    return psycopg.connect(
        dsn,
        row_factory=dict_row,
        connect_timeout=4,
        options="-c statement_timeout=10000 -c timezone=UTC",
    )


class Mill:
    def __init__(self, conn, tenant):
        self.conn = conn
        self.tenant = tenant

    def query(self, sql, *args):
        return self.conn.execute(sql, (self.tenant, *args))

    def versions(self, lock=False):
        sql = "SELECT lineage_version,stock_version FROM workspace WHERE tenant=%s"
        row = self.query(sql + (" FOR UPDATE" if lock else "")).fetchone()
        if not row:
            raise Missing("Mill is empty. Run the local seed command.")
        return row

    def lock_inventory(self):
        versions = self.versions(lock=True)
        self.query(
            "SELECT lot FROM stock_balance WHERE tenant=%s ORDER BY lot,location FOR UPDATE"
        ).fetchall()
        return versions

    def advance(self, graph=False):
        self.conn.execute(
            "UPDATE workspace SET stock_version=stock_version+1, lineage_version=lineage_version+%s WHERE tenant=%s",
            (int(graph), self.tenant),
        )

    def edges(self):
        return self.query(
            "SELECT parent,child,qty FROM lineage_edge WHERE tenant=%s ORDER BY parent,child"
        ).fetchall()

    def positions(self):
        return self.query(
            "SELECT lot,location,available,held FROM stock_balance WHERE tenant=%s AND available+held>0 ORDER BY lot,location"
        ).fetchall()

    def active_case(self):
        return self.query(
            "SELECT * FROM recall_case WHERE tenant=%s AND status NOT IN ('CLOSED','CANCELLED')"
        ).fetchone()

    def targets(self, case_id):
        return self.query(
            "SELECT lot,location,qty FROM recall_target WHERE tenant=%s AND case_id=%s ORDER BY lot,location",
            case_id,
        ).fetchall()

    def require_lot(self, lot):
        if not self.query(
            "SELECT 1 FROM lot WHERE tenant=%s AND lot=%s", lot
        ).fetchone():
            raise Missing("Lot does not exist in this mill.")

    def create_lot(self, lot, name):
        if (
            self.query("SELECT count(*) AS n FROM lot WHERE tenant=%s").fetchone()["n"]
            >= 200
        ):
            raise Conflict("Demo lot limit reached. Start a fresh local scenario.")
        if not self.query(
            "INSERT INTO lot (tenant,lot,name) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING lot",
            lot,
            name,
        ).fetchone():
            raise Conflict(f"Lot {lot} already exists. Use a new lot code.")

    def move(
        self,
        event,
        action,
        lot,
        qty,
        src=None,
        dst=None,
        *,
        from_held=False,
        to_held=False,
        case_id=None,
    ):
        """Write one debit/credit pair plus one immutable fact in the caller's transaction."""
        if src:
            debit = "held" if from_held else "available"
            result = self.conn.execute(
                f"UPDATE stock_balance SET {debit}={debit}-%s WHERE tenant=%s AND lot=%s AND location=%s AND {debit}>=%s",
                (qty, self.tenant, lot, src, qty),
            )
            if result.rowcount != 1:
                raise Conflict(
                    f"Insufficient {debit} stock for {lot} at {src}. Refresh quantities."
                )
        if dst:
            self.query(
                """INSERT INTO stock_balance (tenant,lot,location,available,held) VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT (tenant,lot,location) DO UPDATE SET available=stock_balance.available+excluded.available,held=stock_balance.held+excluded.held""",
                lot,
                dst,
                0 if to_held else qty,
                qty if to_held else 0,
            )
        self.query(
            """INSERT INTO movement_ledger (tenant,event,action,lot,qty,src,dst,from_held,to_held,case_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            event,
            action,
            lot,
            qty,
            src,
            dst,
            from_held,
            to_held,
            case_id,
        )

    def reconciled(self):
        """Replay every receipt, movement, consumption and disposition independently."""
        diff = defaultdict(int)
        for row in self.query(
            "SELECT lot,src,dst,qty,from_held,to_held FROM movement_ledger WHERE tenant=%s ORDER BY seq"
        ):
            if row["src"]:
                key = (row["lot"], row["src"], row["from_held"])
                diff[key] -= row["qty"]
                if diff[key] < 0:
                    return False
            if row["dst"]:
                diff[(row["lot"], row["dst"], row["to_held"])] += row["qty"]
        for position in self.positions():
            for held, column in enumerate(["available", "held"]):
                diff[(position["lot"], position["location"], bool(held))] -= position[
                    column
                ]
        return not any(diff.values())

    def snapshot(self, session):
        versions = self.versions()
        targets = defaultdict(list)
        for row in self.query(
            "SELECT case_id,lot,location,qty FROM recall_target WHERE tenant=%s ORDER BY lot,location"
        ):
            targets[row.pop("case_id")].append(row)
        cases = self.query(
            "SELECT id,lot,reason,status,lineage_version,stock_version,scope FROM recall_case WHERE tenant=%s ORDER BY seq DESC"
        ).fetchall()
        for case in cases:
            case["targets"] = targets[case["id"]]
        return dict(
            **versions,
            user=session.get("username"),
            role=session.get("role"),
            csrf=session.get("csrf"),
            locations=LOCATIONS,
            lots=self.query(
                "SELECT lot,name FROM lot WHERE tenant=%s ORDER BY seq"
            ).fetchall(),
            edges=self.edges(),
            balances=self.positions(),
            cases=cases,
            movements=self.query(
                "SELECT action,lot,src,dst,qty,at FROM movement_ledger WHERE tenant=%s ORDER BY seq DESC LIMIT 2000"
            ).fetchall(),
            audit=self.query(
                'SELECT action,username AS "user",detail,at FROM audit_event WHERE tenant=%s ORDER BY seq DESC LIMIT 2000'
            ).fetchall(),
            reconciled=self.reconciled(),
        )
