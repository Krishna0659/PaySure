"""One encrypted snapshot per systemd activation, restricted to a local sandbox."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from sqlalchemy.engine import make_url
from encrypted_backup import backup


def run():
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    destination = Path(os.environ["STATE_DIRECTORY"])
    if destination.stat().st_mode & 0o077:
        raise ValueError("Backup directory must be private")
    url_file = credentials / "database_url"
    if url_file.stat().st_mode & 0o077:
        raise ValueError("Private database credential required")
    raw = url_file.read_text().strip()
    url = make_url(raw)
    if (url.get_backend_name() != "postgresql" or url.host not in ("127.0.0.1", "localhost")
            or not (url.database or "").startswith(("paysure_test", "paysure_sandbox"))
            or url.query):
        raise ValueError("Only a local sandbox database is eligible")
    os.environ["BACKUP_KEY_FILE"] = str(credentials / "backup_key")
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ.pse")
    return backup(raw, destination / name)


if __name__ == "__main__":
    print(json.dumps(run()))
