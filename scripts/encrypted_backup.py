"""Authenticated streaming backups. Restore only into a new, isolated local DB.

Usage: BACKUP_KEY_FILE=/run/secrets/backup_key DATABASE_URL=... python scripts/encrypted_backup.py backup /backups/DATE.pse
       BACKUP_KEY_FILE=... RESTORE_DATABASE_URL=postgresql://.../paysure_restore_NAME python scripts/encrypted_backup.py restore /backups/DATE.pse
Key file contains exactly 32 random bytes; keep in separate managed secret storage.
"""

import argparse, hashlib, json, os, pathlib, struct, subprocess, tempfile, time
from datetime import datetime, timezone
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from sqlalchemy.engine import make_url

MAGIC = b"PAYSURE-BACKUP-1\n"


def key_bytes():
    path = pathlib.Path(os.environ["BACKUP_KEY_FILE"])
    if path.stat().st_mode & 0o077:
        raise ValueError("Backup key permissions must be 0600")
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("Backup key must be 32 random bytes")
    return key


def pg_environment(url):
    url = make_url(url)
    if url.get_backend_name() != "postgresql":
        raise ValueError("PostgreSQL required")
    env = os.environ.copy()
    env.update(
        PGHOST=url.host or "",
        PGPORT=str(url.port or 5432),
        PGUSER=url.username or "",
        PGPASSWORD=url.password or "",
        PGDATABASE=url.database or "",
    )
    return env


def executable(name):
    if os.name == "nt":
        name += ".exe"
    return str(pathlib.Path(os.environ.get("PG_BIN", "/usr/bin")) / name)


def backup(url, destination):
    started = time.monotonic()
    path = pathlib.Path(destination)
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key_bytes()), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(MAGIC)
    digest = hashlib.sha256()
    size = 0
    # No plaintext archive on disk. Failed dumps never replace a good archive.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
        temp = pathlib.Path(target.name)
        os.chmod(temp, 0o600)
        try:
            target.write(MAGIC + nonce)
            with subprocess.Popen(
                [executable("pg_dump"), "--format=custom", "--no-owner", "--no-acl"],
                env=pg_environment(url),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as process:
                while chunk := process.stdout.read(1024 * 1024):
                    digest.update(chunk)
                    size += len(chunk)
                    target.write(encryptor.update(chunk))
                # Never include provider/DB connection strings in errors.
                if process.wait() != 0:
                    raise RuntimeError("pg_dump failed")
            target.write(encryptor.finalize())
            target.write(encryptor.tag)
            target.flush()
            os.fsync(target.fileno())
            target.close()
            os.replace(temp, path)
        finally:
            target.close()
            temp.unlink(missing_ok=True)
    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "plaintext_sha256": digest.hexdigest(),
        "bytes": size,
        "seconds": round(time.monotonic() - started, 3),
    }


def restore(url, source):
    parsed = make_url(url)
    if parsed.host not in ("127.0.0.1", "localhost", "postgres") or not (
        parsed.database or ""
    ).startswith("paysure_restore_"):
        raise ValueError(
            "Restore restricted to isolated local paysure_restore_* databases"
        )
    started = time.monotonic()
    path = pathlib.Path(source)
    if path.stat().st_size < len(MAGIC) + 12 + 16:
        raise ValueError("Truncated backup archive")
    with path.open("rb") as stream, tempfile.NamedTemporaryFile() as plain:
        if os.name != 'nt':
            os.chmod(plain.name, 0o600)
        if stream.read(len(MAGIC)) != MAGIC:
            raise ValueError("Unknown backup format")
        nonce = stream.read(12)
        stream.seek(-16, 2)
        tag = stream.read(16)
        decryptor = Cipher(
            algorithms.AES(key_bytes()), modes.GCM(nonce, tag)
        ).decryptor()
        decryptor.authenticate_additional_data(MAGIC)
        remaining = path.stat().st_size - len(MAGIC) - 12 - 16
        stream.seek(len(MAGIC) + 12)
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            remaining -= len(chunk)
            plain.write(decryptor.update(chunk))
        plain.write(decryptor.finalize())
        plain.flush()  # Authenticate BEFORE any restore.
        from sqlalchemy import create_engine, text

        engine = create_engine(url)
        with engine.connect() as conn:
            if conn.execute(
                text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")
            ).scalar():
                raise ValueError("Target must be empty; never overwrite a database")
        engine.dispose()
        plain.seek(0)
        result = subprocess.run(
            [
                executable("pg_restore"),
                "--exit-on-error",
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                "--dbname",
                parsed.database,
            ],
            env=pg_environment(url),
            stdin=plain,
            capture_output=True,
        )
        if result.returncode:
            raise RuntimeError("pg_restore failed; target transaction rolled back")
    return {
        "restored_at": datetime.now(timezone.utc).isoformat(),
        "seconds": round(time.monotonic() - started, 3),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("path")
    args = parser.parse_args()
    result = (
        backup(os.environ["DATABASE_URL"], args.path)
        if args.action == "backup"
        else restore(os.environ["RESTORE_DATABASE_URL"], args.path)
    )
    print(json.dumps(result, indent=2))
