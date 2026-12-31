"""Run against an isolated, disposable local PostgreSQL database. No mocks."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def backend():
    url = os.environ.get("TEST_DATABASE_URL", "")
    info = psycopg.conninfo.conninfo_to_dict(url)
    db = info.get("dbname", "")
    if (
        os.environ.get("APP_ENV") != "test"
        or info.get("host") not in {"127.0.0.1", "localhost", "::1"}
        or {"hostaddr", "service"} & info.keys()
        or (db not in {"qa", "test"} and not db.endswith("_test"))
    ):
        pytest.fail(
            "Use APP_ENV=test and TEST_DATABASE_URL pointing to local qa, test or *_test"
        )
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url)
        mp.setenv("DEMO_PASSWORD", secrets.token_urlsafe(24))
        mp.setenv("APP_ORIGIN", "http://testserver")
        from apps.api import manage
        from apps.api.main import app

        manage.migrate()
        manage.migrate()  # no duplicate migrations
        yield app, manage


@pytest.fixture
def fresh(backend):
    app, manage = backend
    manage.reset_demo()
    return app


@pytest.fixture
def db(fresh):
    with psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True) as conn:
        yield conn


class Desk:
    def __init__(self, app, user="controller"):
        self.client = TestClient(app, raise_server_exceptions=False)
        self.client.headers.update({"Origin": os.environ["APP_ORIGIN"]})
        if user:
            self.login(user)

    def login(self, user):
        assert self.client.post(
            "/api/login", json={"user": user, "password": os.environ["DEMO_PASSWORD"]}
        ).is_success
        state = self.read()
        assert state["user"] == user and state["csrf"]
        self.client.headers["X-CSRF-Token"] = state["csrf"]

    def read(self):
        response = self.client.get("/api/state")
        assert response.status_code == 200, response.text
        state = response.json()
        assert set(state) >= {
            "user",
            "role",
            "csrf",
            "lineage_version",
            "stock_version",
            "locations",
            "lots",
            "edges",
            "balances",
            "cases",
            "movements",
            "audit",
            "reconciled",
        }
        return state

    def submit(self, path, payload=None, key=None):
        return self.client.post(
            "/api/" + path,
            json=payload or {},
            headers={"Idempotency-Key": key or str(uuid4())},
        )

    def post(self, path, payload=None, status=200, key=None):
        response = self.submit(path, payload, key)
        if status == 200:
            assert response.is_success, (path, response.text)
        else:
            assert response.status_code == status, (path, response.text)
            assert all(response.json()[k] for k in ("code", "message", "request_id"))
        return response

    def start(self, lot="YN-042"):
        self.post(
            "recalls", {"lot": lot, "reason": "Colour deviation in synthetic run"}
        )
        draft = self.read()["cases"][0]
        assert draft["status"] == "DRAFT"
        return "recalls/" + draft["id"] + "/"

    def preview(self, path):
        self.post(path + "preview")
        case = self.read()["cases"][0]
        assert case["status"] == "PREVIEWED"
        return {k: case[k] for k in ("lineage_version", "stock_version")}


@pytest.fixture
def desk(fresh):
    return Desk(fresh)


def receive(code="AS-101", qty=70):
    return {"lot": code, "name": "Indigo test", "qty": qty, "location": "MILL"}


def transform(inputs, outputs):
    return {
        "location": "MILL",
        "inputs": [{"lot": code, "qty": qty} for code, qty in inputs],
        "outputs": [
            {"lot": code, "qty": qty, "name": "Derived yarn"} for code, qty in outputs
        ],
    }


def move(lot="MX-201", qty=30, dst="DISPATCH", src="MILL"):
    return {"lot": lot, "qty": qty, "src": src, "dst": dst}


def disposition(lot="RB-302", qty=160, location="DISPATCH", kind="RETURN"):
    return {"lot": lot, "qty": qty, "location": location, "kind": kind}


def positions(state):
    return {
        (p["lot"], p["location"]): (p["available"], p["held"])
        for p in state["balances"]
        if p["available"] or p["held"]
    }


def race(left, right):
    gate = Barrier(2, timeout=10)

    def go(call):
        gate.wait()
        return call().status_code

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(go, [left, right]))


def test_seed_and_read_model(desk, backend):
    s = desk.read()
    assert positions(s) == {
        ("MX-201", "MILL"): (360, 0),
        ("RB-301", "DEPOT"): (200, 0),
        ("RB-302", "DISPATCH"): (160, 0),
    }
    assert s["reconciled"] and len(s["lots"]) == 7 and len(s["edges"]) == 6
    assert set(s["locations"]) == {"MILL", "DEPOT", "DISPATCH"}
    assert all(e["qty"] > 0 for e in s["edges"])
    for stream in ["movements", "audit"]:
        times = [datetime.fromisoformat(e["at"]) for e in s[stream]]
        assert times and times == sorted(times, reverse=True)
        assert all(t.utcoffset() == timedelta(0) for t in times)
    backend[1].seed()
    assert positions(desk.read()) == positions(s)
    assert desk.read()["movements"] == s["movements"]


def test_login_role_csrf_expiry_and_logout(fresh, db):
    guest = Desk(fresh, None)
    assert guest.read()["user"] is None and guest.read()["csrf"] is None
    guest.post("receipts", receive(), 401)
    assert (
        guest.client.post(
            "/api/login", json={"user": "controller", "password": "incorrect password"}
        ).status_code
        == 401
    )
    guest.client.headers["Origin"] = "https://wrong.invalid"
    assert (
        guest.client.post(
            "/api/login",
            json={"user": "controller", "password": os.environ["DEMO_PASSWORD"]},
        ).status_code
        == 403
    )
    user = Desk(fresh, "auditor")
    assert user.read()["role"] == "auditor"
    user.post("receipts", receive(), 403)
    user.post("recalls", {"lot": "YN-042", "reason": "An audit"}, 403)
    user.login("clerk")
    user.post("receipts", receive())
    user.post("recalls", {"lot": "YN-042", "reason": "Clerk role"}, 403)
    with user.client as c:
        csrf = c.headers.pop("X-CSRF-Token")
        user.post("receipts", receive("NO-01"), 403)
        c.headers["X-CSRF-Token"] = "invalid"
        user.post("logout", status=403)
        c.headers["X-CSRF-Token"] = csrf
        c.headers["Origin"] = "https://wrong.invalid"
        user.post("receipts", receive("NO-01"), 403)
        del c.headers["Origin"]
        user.post("receipts", receive("NO-01"), 403)
        c.headers["Origin"] = os.environ["APP_ORIGIN"]
        token = c.cookies.get("mill_session")
        assert (
            token
            and not db.execute(
                "SELECT 1 FROM session_token WHERE digest=%s", (token,)
            ).fetchall()
        )
        user.post("logout")
        assert user.read()["user"] is None
        c.cookies.set("mill_session", token)
        user.post("receipts", receive("NO-01"), 401)
    controller = Desk(fresh)
    db.execute("UPDATE session_token SET expires_at=now()-interval '1 minute'")
    controller.post("receipts", receive("NO-01"), 401)


def test_workspace_isolation_and_protected_recall_transitions(fresh, desk):
    path = desk.start()
    preview = desk.preview(path)
    clerk = Desk(fresh, "clerk")
    other = Desk(fresh, "other")
    assert not other.read()["cases"]
    for action, body in [
        ("preview", {}),
        ("cancel", {}),
        ("confirm", preview),
        ("dispositions", disposition()),
        ("close", {}),
    ]:
        clerk.post(path + action, body, 403)
        other.post(path + action, body, 404)
    other.post("receipts", receive("OT-003"))
    assert not any(l["lot"] == "OT-003" for l in desk.read()["lots"])
    assert desk.read()["cases"][0]["status"] == "PREVIEWED"
    desk.post(path + "confirm", preview)
    assert not any(p["held"] for p in other.read()["balances"])


def test_concurrent_receipt_replay_and_conflict(fresh, desk):
    other = Desk(fresh)
    key = str(uuid4())
    initial = desk.read()
    statuses = race(
        lambda: desk.submit("receipts", receive(), key),
        lambda: other.submit("receipts", receive(), key),
    )
    assert all(200 <= n < 300 for n in statuses)
    desk.post("receipts", receive(), key=key)
    desk.post("receipts", receive(qty=71), 409, key)
    desk.post("movements", move(), 409, key)
    s = desk.read()
    assert positions(s)["AS-101", "MILL"] == (70, 0)
    assert len(s["movements"]) == len(initial["movements"]) + 1
    assert len(s["audit"]) == len(initial["audit"]) + 1
    assert s["reconciled"]


def test_input_bounds_and_immutability(desk):
    s = desk.read()
    for invalid in [0, -1, 1.5, True, "2", None, 1000001]:
        desk.post("receipts", receive(qty=invalid), 422)
    for bad in [
        {"user": "other"},
        {"tenant_id": "elsewhere"},
        {"name": " "},
        {"name": "x" * 61},
        {"lot": "invalid lot!"},
        {"lot": "B" * 21},
    ]:
        desk.post("receipts", receive() | bad, 422)
    assert desk.client.post("/api/receipts", json=receive()).status_code in (400, 422)
    assert desk.submit("receipts", receive(), "bad").status_code in (400, 422)
    assert (
        desk.submit("receipts", receive() | {"name": "n" * 100_000}).status_code == 413
    )
    for invalid in [
        move(qty=361),
        move(src="MILL", dst="MILL"),
        move("RB-302", 1, "DEPOT", "DISPATCH"),
    ]:
        assert desk.submit("movements", invalid).status_code in (409, 422)
    for invalid in [
        transform([("MX-201", 100)], [("MX-201", 50), ("AA-1", 50)]),  # cycle
        transform([("MX-201", 100)], [("YN-042", 50), ("AA-2", 50)]),  # ancestor
        transform([("MX-201", 10)], [("AA-1", 5), ("AA-2", 4)]),
        transform([("MX-201", 10)], [("AA-1", 5), ("AA-2", 6)]),
        transform([("MX-201", 370)], [("AA-1", 180), ("AA-2", 190)]),
        transform([("MX-201", 10)], [("AA-1", 5), ("AA-1", 5)]),
        transform([("MX-201", 5), ("MX-201", 5)], [("AA-1", 10)]),
        transform([("MX-201", 10)], [("AA-1", 5), ("YN-042", 5)]),
    ]:
        assert desk.submit("transformations", invalid).status_code in (409, 422)
    assert desk.read() == s


def test_split_merge_rejoin_and_conservation(fresh):
    clerk = Desk(fresh, "clerk")
    clerk.post("receipts", receive())
    clerk.post(
        "transformations", transform([("AS-101", 70)], [("AB-01", 40), ("AB-02", 30)])
    )
    clerk.post(
        "transformations", transform([("AB-01", 40), ("AB-02", 30)], [("AD-01", 70)])
    )
    clerk.post("movements", move("AD-01", 30, "DEPOT"))
    investigator = Desk(fresh)
    path = investigator.start("AS-101")
    investigator.preview(path)
    state = investigator.read()
    case = state["cases"][0]
    assert state["reconciled"]
    assert sum(q for q, h in positions(state).values()) == 790
    assert sorted(case["scope"]) == ["AB-01", "AB-02", "AD-01", "AS-101"]
    assert sorted((p["lot"], p["location"], p["qty"]) for p in case["targets"]) == [
        ("AD-01", "DEPOT", 30),
        ("AD-01", "MILL", 40),
    ]


def test_stale_capture_refresh_cancel(desk):
    path = desk.start()
    desk.post(path + "confirm", {"lineage_version": 0, "stock_version": 0}, 409)
    first = desk.preview(path)
    desk.post("movements", move(dst="DEPOT"))
    s = desk.read()
    assert s["lineage_version"] == first["lineage_version"]
    assert s["stock_version"] > first["stock_version"]
    desk.post(path + "confirm", first, 409)
    desk.post(
        path + "confirm", {k: s[k] for k in first}, 409
    )  # forging fresh versions cannot bypass preview
    assert not any(p["held"] for p in desk.read()["balances"])
    second = desk.preview(path)
    assert any(
        t["lot"] == "MX-201" and t["location"] == "DEPOT" and t["qty"] == 30
        for t in desk.read()["cases"][0]["targets"]
    )
    desk.post(
        "transformations", transform([("MX-201", 40)], [("NEW-22", 10), ("NEW-23", 30)])
    )
    assert desk.read()["lineage_version"] > second["lineage_version"]
    desk.post(path + "confirm", second, 409)
    third = desk.preview(path)
    assert "NEW-22" in desk.read()["cases"][0]["scope"]
    desk.post(path + "cancel")
    desk.post(path + "confirm", third, 409)
    desk.post(path + "preview", status=409)
    assert desk.read()["cases"][0]["status"] == "CANCELLED"
    desk.post(desk.start() + "cancel")


def test_quarantine_returns_disposal_close_and_history(desk, fresh):
    path = desk.start()
    preview = desk.preview(path)
    case = desk.read()["cases"][0]
    assert sorted(case["scope"]) == [
        "DY-101",
        "DY-102",
        "MX-201",
        "RB-301",
        "RB-302",
        "YN-042",
    ]
    assert (
        sum(t["qty"] for t in case["targets"]) == 720
    )  # includes cotton in full blended lot
    key = str(uuid4())
    desk.post(path + "confirm", preview, key=key)
    desk.post(path + "confirm", preview, key=key)
    desk.post(path + "confirm", preview, 409)
    s = desk.read()
    assert s["cases"][0]["status"] == "QUARANTINED"
    assert positions(s) == {
        ("MX-201", "MILL"): (0, 360),
        ("RB-301", "DEPOT"): (0, 200),
        ("RB-302", "DISPATCH"): (0, 160),
    }
    desk.post("recalls", {"lot": "YN-043", "reason": "Competing case"}, 409)
    desk.post(path + "cancel", status=409)
    desk.post(path + "preview", status=409)
    desk.post(path + "close", status=409)
    desk.post("receipts", receive("YN-042"), 409)
    desk.post("movements", move(), 409)
    desk.post("movements", move(dst="DEPOT"), 409)
    desk.post(
        "transformations",
        transform([("MX-201", 30)], [("BQ-10", 15), ("BQ-11", 15)]),
        409,
    )
    desk.post("receipts", receive())
    desk.post("movements", move("AS-101", 20, "DEPOT"))
    events = path + "dispositions"
    for invalid in [
        disposition(qty=161),
        disposition(kind="DISPOSE"),
        disposition("AS-101", 5, "MILL", "DISPOSE"),
        disposition("MX-201", 1, "MILL"),
    ]:
        assert desk.submit(events, invalid).status_code in (409, 422)
    desk.post(events, disposition(qty=40))
    s = desk.read()
    assert s["cases"][0]["status"] == "RECONCILING"
    assert positions(s)["RB-302", "MILL"] == (0, 40) and positions(s)[
        "RB-302", "DISPATCH"
    ] == (0, 120)
    desk.post(events, disposition(qty=121), 409)
    desk.post(events, disposition(qty=120))
    desk.post(events, disposition("RB-302", 161, "MILL", "DISPOSE"), 409)
    for lot, loc, qty in [
        ("RB-302", "MILL", 160),
        ("MX-201", "MILL", 360),
        ("RB-301", "DEPOT", 200),
    ]:
        desk.post(path + "close", status=409)
        desk.post(events, disposition(lot, qty, loc, "DISPOSE"))
    desk.post(path + "close")
    desk.post(events, disposition(), 409)
    desk.post(path + "close", status=409)
    desk.post(path + "preview", status=409)
    final = Desk(fresh, "auditor").read()
    assert final["reconciled"]
    assert final["cases"][0]["status"] == "CLOSED"
    assert final["cases"][0]["targets"] == case["targets"]
    assert positions(final) == {
        ("AS-101", "MILL"): (50, 0),
        ("AS-101", "DEPOT"): (20, 0),
    }
    assert len(final["movements"]) > len(s["movements"])


def test_audit_failure_rolls_back_everything(desk, db):
    path = desk.start()
    preview = desk.preview(path)
    initial = desk.read()
    key = str(uuid4())
    db.execute("""CREATE FUNCTION qa_fail_audit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'qa-rollback-private'; END $$""")
    try:
        db.execute(
            "CREATE TRIGGER qa_abort BEFORE INSERT ON audit_event FOR EACH ROW EXECUTE FUNCTION qa_fail_audit()"
        )
        result = desk.submit(path + "confirm", preview, key)
        assert result.status_code in (500, 503)
        assert "qa-rollback-private" not in result.text
        assert all(result.json()[k] for k in ("code", "message", "request_id"))
    finally:
        db.execute("DROP FUNCTION qa_fail_audit() CASCADE")
    assert desk.read() == initial
    desk.post(path + "confirm", preview, key=key)
    assert desk.read()["cases"][0]["status"] == "QUARANTINED"


def test_immutable_streams(desk, db):
    desk.post("receipts", receive())
    for table in ["movement_ledger", "audit_event", "lineage_edge"]:
        with pytest.raises(psycopg.DatabaseError), db.transaction():
            db.execute("DELETE FROM " + table)
            raise AssertionError("History deletion was allowed")
    assert desk.read()["reconciled"]


@pytest.mark.parametrize("order", ["race", "ship_first", "confirm_first"])
def test_confirm_vs_shipment(fresh, desk, order):
    clerk = Desk(fresh, "clerk")
    path = desk.start()
    versions = desk.preview(path)

    def confirm():
        return desk.submit(path + "confirm", versions)

    def ship():
        return clerk.submit("movements", move())

    if order == "race":
        confirmed, shipped = race(confirm, ship)
    elif order == "ship_first":
        shipped, confirmed = ship().status_code, confirm().status_code
    else:
        confirmed, shipped = confirm().status_code, ship().status_code
    assert sorted([confirmed, shipped]) == [200, 409]
    s = desk.read()
    assert s["reconciled"]
    p = positions(s)
    if confirmed == 200:
        assert p["MX-201", "MILL"] == (0, 360)
        assert ("MX-201", "DISPATCH") not in p
    else:
        assert p["MX-201", "MILL"] == (330, 0)
        assert p["MX-201", "DISPATCH"] == (30, 0)
        assert not any(b["held"] for b in s["balances"])


def test_double_spend_and_concurrent_case(fresh, desk):
    other = Desk(fresh)

    def send(d):
        return d.submit("movements", move(qty=280))

    assert sorted(race(lambda: send(desk), lambda: send(other))) == [200, 409]
    assert positions(desk.read())["MX-201", "MILL"] == (80, 0)

    def open_case(d, lot):
        return d.submit("recalls", {"lot": lot, "reason": "Synthetic defect"})

    assert sorted(
        race(lambda: open_case(desk, "YN-042"), lambda: open_case(other, "MX-201"))
    ) == [200, 409]
    assert len(desk.read()["cases"]) == 1 and desk.read()["reconciled"]


def test_database_rejects_cycles_negative_stock_and_foreign_lots(desk, db):
    desk.post("receipts", receive("OUR-LOT"))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("""INSERT INTO lineage_edge (tenant,parent,child,qty,event)
            VALUES ('mill','MX-201','YN-042',1,gen_random_uuid())""")
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "UPDATE stock_balance SET available=-1 WHERE tenant='mill' AND lot='MX-201'"
        )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("""INSERT INTO stock_balance (tenant,lot,location,available)
            VALUES ('annex','OUR-LOT','MILL',20)""")
    assert desk.read()["reconciled"]


def test_reconciliation_detects_drift_and_blocks_confirmation(desk, db):
    path = desk.start("RB-301")
    preview = desk.preview(path)
    # Damage a lot outside the preview. A scope-only comparison cannot catch this.
    db.execute(
        "UPDATE stock_balance SET available=available+2 WHERE tenant='mill' AND lot='MX-201' AND location='MILL'"
    )
    assert not desk.read()["reconciled"]
    desk.post(path + "confirm", preview, 409)
    db.execute(
        "UPDATE stock_balance SET available=available-2 WHERE tenant='mill' AND lot='MX-201' AND location='MILL'"
    )
    assert desk.read()["reconciled"]
    desk.post(path + "confirm", preview)
    assert desk.read()["cases"][0]["status"] == "QUARANTINED"


def test_racing_returns_and_terminal_scope(fresh, desk, db):
    path = desk.start("RB-302")
    preview = desk.preview(path)
    desk.post(path + "confirm", preview)
    other = Desk(fresh)

    def send(d):
        return d.submit(path + "dispositions", disposition(qty=100))

    assert sorted(race(lambda: send(desk), lambda: send(other))) == [200, 409]
    p = positions(desk.read())
    assert p["RB-302", "DISPATCH"] == (0, 60) and p["RB-302", "MILL"] == (0, 100)
    desk.post(path + "dispositions", disposition(qty=60))
    desk.post(path + "dispositions", disposition("RB-302", 160, "MILL", "DISPOSE"))
    desk.post(path + "close")
    for sql in [
        "UPDATE recall_case SET status='DRAFT' WHERE tenant='mill'",
        "DELETE FROM recall_target WHERE tenant='mill'",
        "UPDATE recall_target SET qty=qty+1 WHERE tenant='mill'",
    ]:
        with pytest.raises(psycopg.DatabaseError), db.transaction():
            db.execute(sql)
            raise AssertionError("Terminal case edits were allowed")
    assert desk.read()["reconciled"]
    new_path = desk.start("RB-302")
    desk.post(new_path + "preview", status=409)
    desk.post(new_path + "cancel")


def test_reset_safety(backend, desk, monkeypatch, db):
    manage = backend[1]
    s = desk.read()
    with monkeypatch.context() as env:
        env.setenv("APP_ENV", "production")
        for operation in [manage.seed, manage.reset_demo]:
            with pytest.raises(RuntimeError):
                operation()
    assert s == desk.read()
    db.execute("INSERT INTO workspace (tenant) VALUES ('unknown_qa_tenant')")
    try:
        with pytest.raises(RuntimeError):
            manage.reset_demo()
    finally:
        db.execute("DELETE FROM workspace WHERE tenant='unknown_qa_tenant'")
    assert s == desk.read()


def test_auth_rotation_headers_and_error_redaction(fresh, db, monkeypatch):
    client = TestClient(
        fresh, raise_server_exceptions=False, base_url="https://testserver"
    )
    monkeypatch.setenv("APP_ORIGIN", "https://testserver")
    client.headers["Origin"] = os.environ["APP_ORIGIN"]
    assert client.get("/api/health").json() == {"ok": True}
    assert client.get("/api/ready").json() == {"ok": True}
    assert (
        client.get("/api/state", headers={"Host": "wrong.invalid"}).status_code == 403
    )
    assert client.post("/api/login", content="text").status_code == 415
    secret = os.environ["DEMO_PASSWORD"]
    invalid = client.post(
        "/api/login",
        json={"user": "controller", "password": secret, "role": "controller"},
    )
    assert invalid.status_code == 422 and secret not in invalid.text
    assert invalid.json()["request_id"] == invalid.headers["X-Request-ID"]
    assert invalid.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in invalid.headers["Content-Security-Policy"]
    credentials = {"user": "controller", "password": secret}
    response = client.post("/api/login", json=credentials)
    assert response.is_success
    cookie = response.headers["set-cookie"].lower()
    assert all(
        k in cookie for k in ("httponly", "samesite=strict", "secure", "path=/api")
    )
    old = client.cookies.get("mill_session")
    csrf = client.get("/api/state").json()["csrf"]
    assert client.post("/api/login", json=credentials).is_success
    assert old != client.cookies.get("mill_session")
    assert csrf != client.get("/api/state").json()["csrf"]
    assert db.execute("SELECT count(*) FROM session_token").fetchone()[0] == 1
    stale = client.post(
        "/api/receipts",
        json=receive(),
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())},
    )
    assert stale.status_code == 403
    assert all(
        p.startswith("$argon2id$")
        for (p,) in db.execute("SELECT password_hash FROM membership")
    )
    client.close()


def test_local_login_throttles_failures(fresh, monkeypatch):
    from collections import deque

    from apps.api import auth

    monkeypatch.setattr(auth, "attempts", deque())
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:8000")
    origin = os.environ["APP_ORIGIN"]
    with TestClient(fresh, base_url=origin, headers={"Origin": origin}) as client:
        for _ in range(8):
            assert (
                client.post(
                    "/api/login", json={"user": "absent", "password": "bad"}
                ).status_code
                == 401
            )
        assert (
            client.post(
                "/api/login", json={"user": "absent", "password": "bad"}
            ).status_code
            == 429
        )


def test_migration_batch_rolls_back_and_refuses_modified_history(
    backend, db, monkeypatch, tmp_path
):
    """No schema change or manifest residue after a failed forward migration."""
    manage = backend[1]
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "998_probe.sql").write_text(
        "CREATE TABLE mill_probe_temp (n integer);", encoding="utf-8"
    )
    broken = folder / "999_fail.sql"
    broken.write_text("SELECT 1/0;", encoding="utf-8")
    monkeypatch.setattr(manage, "ROOT", tmp_path)
    before = db.execute(
        "SELECT name,checksum FROM mill_migration ORDER BY name"
    ).fetchall()
    with pytest.raises(psycopg.errors.DivisionByZero):
        manage.migrate()
    assert db.execute("SELECT to_regclass('mill_probe_temp')").fetchone() == (None,)
    assert (
        db.execute("SELECT name,checksum FROM mill_migration ORDER BY name").fetchall()
        == before
    )
    broken.unlink()
    (folder / before[0][0]).write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Checksum mismatch"):
        manage.migrate()
    assert (
        db.execute("SELECT name,checksum FROM mill_migration ORDER BY name").fetchall()
        == before
    )


def test_concurrent_session_limit(fresh, db):
    db.execute("""INSERT INTO session_token (digest,tenant,username,csrf,expires_at)
        SELECT 'synthetic-'||i,'mill','clerk','synthetic',now()+interval '1 hour'
        FROM generate_series(1,127) i""")
    pending = Barrier(2)

    def login_once(_):
        agent = Desk(fresh, None)
        pending.wait(timeout=10)
        return agent.client.post(
            "/api/login",
            json={"user": "clerk", "password": os.environ["DEMO_PASSWORD"]},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(login_once, range(2))) == [200, 429]
    assert db.execute("SELECT count(*) FROM session_token").fetchone() == (128,)


def test_session_limit_waits_for_uncommitted_issuer(fresh):
    from time import monotonic, sleep

    from starlette.requests import Request
    from starlette.responses import Response

    from apps.api.auth import sign_in
    from apps.api.db import connect
    from apps.api.domain import Limited
    from apps.api.models import Login

    body = Login(user="clerk", password=os.environ["DEMO_PASSWORD"])

    def login(c):
        try:
            sign_in(c, Request({"type": "http", "headers": []}), Response(), body)
            return 200
        except Limited:
            return 429

    with connect() as pre:
        pre.execute("""INSERT INTO session_token (digest,tenant,username,csrf,expires_at)
            SELECT 'synthetic-'||i,'mill','clerk','synthetic',now()+interval '1 hour'
            FROM generate_series(1,127) i""")
    with (
        connect() as first,
        connect() as competitor,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        assert login(first) == 200
        task = pool.submit(login, competitor)
        deadline = monotonic() + 7
        blocked = False
        while monotonic() < deadline and not task.done():
            if first.execute(
                "SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s)) AS blocked",
                (competitor.info.backend_pid,),
            ).fetchone()["blocked"]:
                blocked = True
                break
            sleep(0.05)
        first.commit()
        result = task.result()

        assert blocked and result == 429
    with connect() as c:
        n = c.execute("SELECT count(*) AS n FROM session_token").fetchone()["n"]
        assert n == 128
