"""Disposable localhost identities. Never trust user or role from a business payload."""

import secrets
from collections import deque
from hashlib import sha256
from threading import Lock
from time import monotonic

from argon2.exceptions import VerifyMismatchError

from .db import origin, setting
from .domain import Forbidden, Limited, Unauthorized
from .manage import HASHER

COOKIE = "mill_session"
attempts = deque()
login_lock = Lock()


def digest(request):
    token = request.cookies.get(COOKIE, "")
    return sha256(token.encode()).hexdigest()


def identity(conn, request, *, required=True):
    stmt = """SELECT s.tenant,s.username,s.csrf,m.role FROM session_token s
        JOIN membership m USING (tenant,username)
        WHERE s.digest=%s AND s.expires_at>clock_timestamp()"""
    if required:
        stmt += " FOR SHARE OF s,m"
    actor = conn.execute(stmt, (digest(request),)).fetchone()
    if not actor:
        if required:
            raise Unauthorized("Sign in to continue. Your session may have expired.")
        return {"tenant": "mill"}
    if required and not secrets.compare_digest(
        actor["csrf"].encode(), request.headers.get("x-csrf-token", "").encode()
    ):
        raise Forbidden("Your session changed. Refresh before retrying.")
    request.state.scenario = actor["tenant"]
    return actor


def sign_in(conn, request, response, credentials):
    # Serialize expensive password checks in this single-process local runner.
    with login_lock:
        now = monotonic()
        while attempts and attempts[0] < now - 60:
            attempts.popleft()
        if setting() == "local" and len(attempts) >= 8:
            raise Limited("Too many attempts. Try again in a minute.")
        actor = conn.execute(
            "SELECT tenant,username,password_hash FROM membership WHERE username=%s",
            (credentials.user,),
        ).fetchone()
        try:
            if not actor or not HASHER.verify(
                actor["password_hash"], credentials.password
            ):
                raise VerifyMismatchError()
        except VerifyMismatchError:
            if setting() == "local":
                attempts.append(now)
            raise Unauthorized("Check your demo username and password.") from None
        attempts.clear()
    # Hold across the commit, including issuance by another worker.
    conn.execute("SELECT pg_advisory_xact_lock(752417)")
    request.state.scenario = actor["tenant"]
    conn.execute(
        "DELETE FROM session_token WHERE digest=%s OR expires_at<=now()",
        (digest(request),),
    )
    if conn.execute("SELECT count(*) AS n FROM session_token").fetchone()["n"] >= 128:
        raise Limited(
            "Local session limit reached. Sign out another session or reset the demo."
        )
    token = secrets.token_urlsafe(32)
    conn.execute(
        """INSERT INTO session_token (digest,tenant,username,csrf,expires_at)
        VALUES (%s,%s,%s,%s,now()+interval '4 hours')""",
        (
            sha256(token.encode()).hexdigest(),
            actor["tenant"],
            actor["username"],
            secrets.token_urlsafe(32),
        ),
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=14400,
        httponly=True,
        secure=origin().startswith("https://"),
        samesite="strict",
        path="/api",
    )


def sign_out(conn, request, response):
    identity(conn, request)
    conn.execute("DELETE FROM session_token WHERE digest=%s", (digest(request),))
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        secure=origin().startswith("https://"),
        samesite="strict",
    )
