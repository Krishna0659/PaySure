"""Start the installed backend on loopback and probe HTTP plus migrated tables.

Run with DATABASE_URL pointing at a migrated local database, SECRET_KEY set and
money disabled. This script does not create users, mutate rows or call providers.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from sqlalchemy import create_engine, select
from app.models import User, Invoice, Milestone, Dispute
from app.core.config import settings

if settings.LIVE_MONEY_ENABLED or settings.PAYMENT_OPERATING_MODEL_APPROVED:
    raise RuntimeError("Smoke test requires money and approval switches off")
engine = create_engine(settings.DATABASE_URL)
with engine.connect() as conn:
    for model in (User, Invoice, Milestone, Dispute):
        conn.execute(select(model).limit(1)).all()
engine.dispose()

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
with tempfile.TemporaryFile(mode="w+") as log:
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=tempfile.gettempdir(),
        env={**os.environ, "DEBUG": "false"},
        stdout=log,
        stderr=log,
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read())
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=1
                ) as response:
                    assert json.load(response)["status"] == "ok"
                break
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.1)
        else:
            raise RuntimeError("Backend startup timed out")
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/v1/users/me", timeout=2
            )
        except urllib.error.HTTPError as exc:
            assert exc.code == 401, exc.code
        else:
            raise AssertionError("Anonymous profile request did not fail closed")
        print(
            "PASS: migrated model queries, installed backend startup, HTTP health, anonymous request rejected"
        )
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
