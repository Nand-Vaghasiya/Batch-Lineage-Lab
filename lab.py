"""Cross-platform local launcher. Root commands never target a remote database."""

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
ENV = ROOT / ".env"
PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WEB = ROOT / "apps/web"
NPM = shutil.which("npm") or "npm"
ORIGIN = "http://127.0.0.1:8000"


def run(*cmd, cwd=ROOT):
    subprocess.run(cmd, check=True, cwd=cwd)


def bootstrap():
    if not ENV.exists():
        pwd = secrets.token_hex(24)
        url = f"postgresql://mill:{pwd}@127.0.0.1:55432/mill"
        with os.fdopen(
            os.open(ENV, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as f:
            f.write(
                f"APP_ENV=local\nAPP_ORIGIN={ORIGIN}\nDEMO_PASSWORD={secrets.token_urlsafe(20)}\nPOSTGRES_PASSWORD={pwd}\nDATABASE_URL={url}\nTEST_DATABASE_URL={url}_test\n"
            )
    if not PY.exists():
        run(sys.executable, "-m", "venv", ".venv")
    run(PY, "-m", "pip", "install", "-r", "requirements.lock")
    run(NPM, "ci", "--no-audit", cwd=WEB)
    run(NPM, "run", "build", cwd=WEB)


def manage(action):
    run(PY, "-m", "apps.api.manage", action)


def serve(port):
    return [
        PY,
        "-m",
        "uvicorn",
        "apps.api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--no-access-log",
    ]


def main(action):
    if action == "bootstrap":
        return bootstrap()
    if ENV.exists():
        for line in ENV.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k, v)
    if action == "down":
        return run("docker", "compose", "down")
    if action == "db":
        return run("docker", "compose", "up", "-d", "--wait", "db")
    if action == "build":
        return run(NPM, "run", "build", cwd=WEB)
    if action == "up":
        manage("migrate")
        manage("seed")
        if os.environ.get("APP_ORIGIN") != ORIGIN:
            raise SystemExit("Use APP_ORIGIN=" + ORIGIN)
        return run(*serve(8000))
    if action in ("seed", "reset-demo", "migrate"):
        return manage(action)
    if action == "check":
        run(PY, "-m", "ruff", "check", "apps/api", "tests", "bench", "lab.py", "tools")
        run(
            PY,
            "-m",
            "ruff",
            "format",
            "--check",
            "apps/api",
            "tests",
            "bench",
            "lab.py",
            "tools",
        )
        run(NPM, "run", "lint", cwd=WEB)
        run(NPM, "run", "build", cwd=WEB)
        return run(PY, "tools/scan.py")
    if action == "audit":
        run(NPM, "audit", "--audit-level=high", cwd=WEB)
        return run(
            PY,
            "-m",
            "pip_audit",
            "-r",
            "requirements.lock",
            "--no-deps",
            "--disable-pip",
        )
    if action not in ("test", "bench", "e2e"):
        raise SystemExit(
            "Choose bootstrap, db, build, up, seed, reset-demo, check, audit, test, e2e, bench or down"
        )
    db = os.environ["TEST_DATABASE_URL"]
    target = urlsplit(db)
    if (
        target.hostname not in {"localhost", "127.0.0.1", "::1"}
        or target.query
        or not (target.path.endswith("_test") or target.path == "/test")
        or db == os.environ.get("DATABASE_URL")
    ):
        raise SystemExit(
            "Provide a separate loopback TEST_DATABASE_URL ending in _test."
        )
    os.environ.update(
        APP_ENV="test",
        DATABASE_URL=db,
        DEMO_PASSWORD=secrets.token_urlsafe(24),
        APP_ORIGIN="http://127.0.0.1:8017",
    )
    if action == "test":
        return run(
            PY,
            "-m",
            "pytest",
            "-q",
            "--cov=apps.api",
            "--cov-report=term-missing",
            "--cov-fail-under=80",
        )
    if action == "bench":
        return run(PY, "-m", "bench.run", "--output", "bench-local.json")
    manage("migrate")
    manage("reset-demo")
    with subprocess.Popen(serve(8017)) as proc:
        try:
            for _ in range(80):
                if proc.poll() is not None:
                    raise SystemExit("Test server failed to start")
                try:
                    with urlopen(
                        os.environ["APP_ORIGIN"] + "/api/ready", timeout=1
                    ) as res:
                        if res.status == 200:
                            break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise SystemExit("Test server never became ready")
            if proc.poll() is not None:
                raise SystemExit("Test port in use")
            run(NPM, "test", cwd=WEB)
        finally:
            proc.terminate()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
