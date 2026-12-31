"""Local-only setup. Migrations are atomic, checksummed and safe to repeat."""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher

from .commands import execute
from .db import Mill, connect
from .models import Movement, Receipt, Transform

ROOT = Path(__file__).resolve().parents[2]
HASHER = PasswordHasher()


def migrate():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(752416)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS mill_migration (name text PRIMARY KEY,checksum text NOT NULL)"
        )
        for path in sorted((ROOT / "migrations").glob("[0-9]*.sql")):
            source = path.read_text(encoding="utf-8")
            checksum = sha256(source.encode()).hexdigest()
            row = conn.execute(
                "SELECT checksum FROM mill_migration WHERE name=%s", (path.name,)
            ).fetchone()
            if not row:
                conn.execute(source)
                conn.execute(
                    "INSERT INTO mill_migration VALUES (%s,%s)", (path.name, checksum)
                )
            elif row["checksum"] != checksum:
                raise RuntimeError(
                    f"Checksum mismatch on {path.name}. Restore the original migration."
                )


def _seed(conn):
    password = os.environ["DEMO_PASSWORD"]
    if not 12 <= len(password) <= 256:
        raise RuntimeError(
            "Set DEMO_PASSWORD to a fresh local password, 12 to 256 characters."
        )
    commands = json.loads((ROOT / "fixtures/mill.json").read_text(encoding="utf-8"))
    models = {"RECEIVE": Receipt, "MOVE": Movement, "TRANSFORM": Transform}
    for tenant, accounts in (
        ("mill", ["controller", "clerk", "auditor"]),
        ("annex", ["other"]),
    ):
        db = Mill(conn, tenant)
        if not db.query(
            "INSERT INTO workspace (tenant) VALUES (%s) ON CONFLICT DO NOTHING RETURNING tenant"
        ).fetchone():
            continue
        for username in accounts:
            role = "controller" if username == "other" else username
            db.query(
                "INSERT INTO membership (tenant,username,role,password_hash) VALUES (%s,%s,%s,%s)",
                username,
                role,
                HASHER.hash(password),
            )
        actor = {"username": accounts[0], "role": "controller"}
        for action, raw in commands:
            execute(
                db,
                actor,
                action,
                models[action].model_validate(raw).model_dump(),
                uuid4(),
                uuid4(),
            )


def seed():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(752416)")
        _seed(conn)


def reset_demo():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(752416)")
        if not conn.execute(
            "SELECT 1 FROM mill_migration WHERE name='001_mill.sql'"
        ).fetchone():
            raise RuntimeError("Not a migrated demo database.")
        if conn.execute(
            "SELECT 1 FROM workspace WHERE tenant NOT IN ('mill','annex')"
        ).fetchone():
            raise RuntimeError("Refusing to reset an unknown workspace.")
        conn.execute("""TRUNCATE session_token, membership, idempotency_key, movement_ledger,
        audit_event, recall_target, recall_case, stock_balance, lineage_edge, lot, workspace RESTART IDENTITY""")
        _seed(conn)


if __name__ == "__main__":
    actions = {"migrate": migrate, "seed": seed, "reset-demo": reset_demo}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
