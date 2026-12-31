"""One transaction per command. Callers must authenticate before dispatch."""

import hashlib
import json
from uuid import uuid4

from .domain import Conflict, Forbidden, Missing, Stale, check_transform, descendants

STOCK = {"RECEIVE", "TRANSFORM", "MOVE"}
HOLDING = {"QUARANTINED", "RECONCILING"}


def execute(db, actor, action, payload, key, event, case_id=None):
    role = actor["role"]
    if role != "controller" and not (role == "clerk" and action in STOCK):
        raise Forbidden("This account cannot perform that action.")

    versions = db.lock_inventory()
    name = actor["username"]
    signature = json.dumps([action, payload, str(case_id)], sort_keys=True).encode()
    fingerprint = hashlib.sha256(signature).hexdigest()
    old = db.query(
        "SELECT fingerprint FROM idempotency_key WHERE tenant=%s AND username=%s AND key=%s",
        name,
        key,
    ).fetchone()
    if old:
        if old["fingerprint"] != fingerprint:
            raise Conflict("This request key was used for a different command.")
        return
    active = db.active_case()
    if action in STOCK:
        if (
            db.query(
                "SELECT count(*) AS n FROM audit_event WHERE tenant=%s AND action IN ('RECEIVE','TRANSFORM','MOVE')"
            ).fetchone()["n"]
            >= 1000
        ):
            raise Conflict(
                "Inventory command limit reached. Start a fresh local scenario."
            )
        detail = inventory(db, event, active, action, payload)
    elif action == "DRAFT":
        if active:
            raise Conflict(
                f"Case {str(active['id'])[:8]} is open for {active['lot']}. Complete it first."
            )
        if (
            db.query(
                "SELECT count(*) AS n FROM recall_case WHERE tenant=%s"
            ).fetchone()["n"]
            >= 50
        ):
            raise Conflict("Case limit reached. Start a fresh local scenario.")
        db.require_lot(payload["lot"])
        case_id = uuid4()
        db.query(
            """INSERT INTO recall_case (tenant,id,lot,reason,status,lineage_version,stock_version)
            VALUES (%s,%s,%s,%s,'DRAFT',%s,%s)""",
            case_id,
            payload["lot"],
            payload["reason"],
            versions["lineage_version"],
            versions["stock_version"],
        )
        detail = payload["lot"]
    else:
        if not active or active["id"] != case_id:
            if not db.query(
                "SELECT 1 FROM recall_case WHERE tenant=%s AND id=%s", case_id
            ).fetchone():
                raise Missing("Case not found in this mill.")
            raise Conflict("This case is already closed or cancelled.")
        detail = recall(db, event, active, versions, action, payload)
    if case_id:
        detail = f"{detail} · Case {str(case_id)[:8]}"
    db.query(
        "INSERT INTO idempotency_key (tenant,username,key,fingerprint) VALUES (%s,%s,%s,%s)",
        name,
        key,
        fingerprint,
    )
    db.query(
        "INSERT INTO audit_event (tenant,username,action,detail,event) VALUES (%s,%s,%s,%s,%s)",
        name,
        action,
        detail,
        event,
    )


def inventory(db, event, active, action, p):
    flagged = set(active["scope"]) if active and active["status"] in HOLDING else set()
    involved = (
        {p["lot"]}
        if action != "TRANSFORM"
        else {part["lot"] for part in p["inputs"] + p["outputs"]}
    )
    if involved & flagged:
        raise Conflict(
            "Lot under quarantine. Only case returns and disposal are allowed."
        )
    if action == "RECEIVE":
        db.create_lot(p["lot"], p["name"])
        db.move(event, action, p["lot"], p["qty"], dst=p["location"])
        detail = f"{p['lot']} · {p['qty']} kg at {p['location']}"
    elif action == "MOVE":
        db.require_lot(p["lot"])
        if p["src"] == p["dst"]:
            raise Conflict("Choose a different destination.")
        kind = "SHIP" if p["dst"] == "DISPATCH" else "TRANSFER"
        db.move(event, kind, p["lot"], p["qty"], src=p["src"], dst=p["dst"])
        detail = f"{p['lot']} · {p['qty']} kg · {p['src']} → {p['dst']}"
    else:
        inputs = [(part["lot"], part["qty"]) for part in p["inputs"]]
        outputs = [(part["lot"], part["qty"]) for part in p["outputs"]]
        check_transform(inputs, outputs)
        for parent, qty in inputs:
            db.require_lot(parent)
            db.move(event, "CONSUME", parent, qty, src=p["location"])
        for output in p["outputs"]:
            db.create_lot(output["lot"], output["name"])
            db.move(event, "PRODUCE", output["lot"], output["qty"], dst=p["location"])
            for parent, qty in inputs:
                amount = qty if len(inputs) > 1 else output["qty"]
                db.query(
                    "INSERT INTO lineage_edge (tenant,parent,child,qty,event) VALUES (%s,%s,%s,%s,%s)",
                    parent,
                    output["lot"],
                    amount,
                    event,
                )
        detail = (
            ", ".join(code for code, _ in inputs)
            + " → "
            + ", ".join(code for code, _ in outputs)
        )
    db.advance(graph=action != "MOVE")
    return detail


def calculate(db, root):
    scope = descendants(root, [(e["parent"], e["child"]) for e in db.edges()])
    targets = [
        {"lot": b["lot"], "location": b["location"], "qty": b["available"]}
        for b in db.positions()
        if b["lot"] in scope and b["available"]
    ]
    return sorted(scope), targets


def recall(db, event, case, versions, action, p):
    cid = case["id"]
    lot = case["lot"]
    status = case["status"]
    detail = lot
    if action == "CANCEL" and status in ("DRAFT", "PREVIEWED"):
        new = "CANCELLED"
    elif action == "PREVIEW" and status in ("DRAFT", "PREVIEWED"):
        if (
            status == "PREVIEWED"
            and all(case[k] == v for k, v in versions.items())
            and db.query(
                "SELECT count(*) AS n FROM audit_event WHERE tenant=%s AND action='PREVIEW'"
            ).fetchone()["n"]
            >= 1000
        ):
            raise Conflict("The saved preview is current. Confirm or cancel this case.")
        scope, targets = calculate(db, lot)
        if not targets:
            raise Conflict(
                "No remaining stock in this scope. Cancel the draft and select another lot."
            )
        db.conn.execute(
            """UPDATE recall_case SET lineage_version=%s,stock_version=%s,scope=%s
            WHERE tenant=%s AND id=%s""",
            (
                versions["lineage_version"],
                versions["stock_version"],
                scope,
                db.tenant,
                cid,
            ),
        )
        db.query("DELETE FROM recall_target WHERE tenant=%s AND case_id=%s", cid)
        for target in targets:
            db.query(
                "INSERT INTO recall_target (tenant,case_id,lot,location,qty) VALUES (%s,%s,%s,%s,%s)",
                cid,
                target["lot"],
                target["location"],
                target["qty"],
            )
        new = "PREVIEWED"
        detail = f"{lot} · {len(scope)} lots · {sum(t['qty'] for t in targets)} kg"
    elif action == "CONFIRM" and status == "PREVIEWED":
        scope, targets = calculate(db, lot)
        if (
            p != versions
            or any(case[k] != v for k, v in versions.items())
            or scope != case["scope"]
            or targets != db.targets(cid)
        ):
            raise Stale(
                "Stock or lineage changed. Refresh the preview before confirming."
            )
        if not db.reconciled():
            raise Conflict(
                "Ledger mismatch. Restore the local scenario before continuing."
            )
        for target in targets:
            location = target["location"]
            db.move(
                event,
                "QUARANTINE",
                target["lot"],
                target["qty"],
                src=location,
                dst=location,
                to_held=True,
                case_id=cid,
            )
        db.advance()
        new = "QUARANTINED"
    elif action == "DISPOSITION" and status in HOLDING:
        if p["lot"] not in case["scope"]:
            raise Conflict("This lot is outside the case scope.")
        returning = p["kind"] == "RETURN"
        if returning != (p["location"] == "DISPATCH"):
            raise Conflict(
                "Return dispatched stock before disposing of it at the mill."
            )
        # A client can always finish a case, even after exhausting partial operations.
        if (
            db.query(
                "SELECT count(*) AS n FROM audit_event WHERE tenant=%s AND action='DISPOSITION'"
            ).fetchone()["n"]
            >= 1000
        ) and any(
            b["lot"] == p["lot"]
            and b["location"] == p["location"]
            and b["held"] > p["qty"]
            for b in db.positions()
        ):
            raise Conflict(
                "Partial entry limit reached. Enter the full held quantity at this location."
            )
        db.move(
            event,
            p["kind"],
            p["lot"],
            p["qty"],
            src=p["location"],
            dst="MILL" if returning else None,
            from_held=True,
            to_held=returning,
            case_id=cid,
        )
        db.advance()
        detail = f"{p['kind']} · {p['lot']} · {p['qty']} kg from {p['location']}"
        new = "RECONCILING"
    elif action == "CLOSE" and status in HOLDING:
        if any(b["lot"] in case["scope"] for b in db.positions()):
            raise Conflict("Return and dispose of all affected stock before closing.")
        disposed = db.query(
            "SELECT sum(qty) AS total FROM movement_ledger WHERE tenant=%s AND case_id=%s AND action='DISPOSE'",
            cid,
        ).fetchone()["total"]
        if disposed != sum(t["qty"] for t in db.targets(cid)) or not db.reconciled():
            raise Conflict("Ledger and case totals must reconcile before closure.")
        new = "CLOSED"
    else:
        raise Conflict(f"Cannot {action.lower()} a case in {status.lower()} status.")
    db.conn.execute(
        "UPDATE recall_case SET status=%s WHERE tenant=%s AND id=%s",
        (new, db.tenant, cid),
    )
    return detail
