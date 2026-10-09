import os, subprocess, sys, time, uuid, json
from pathlib import Path
from sqlalchemy.orm import Session
from app.models import User, Invoice
from app.core.policy import Actor
from app.schemas.message import MessageCreate
from app.services.message_service import send_message
from tests.db_support import temporary_database, migrate


def test_two_processes_receive_persisted_chat(tmp_path):
    with temporary_database() as (url, engine):
        migrate(url)
        with Session(engine) as db:
            user = User(
                clerk_id="process-chat",
                email="process@example.com",
                full_name="Process fixture",
                role="client",
                is_active=True,
                is_onboarded=True,
            )
            db.add(user)
            db.flush()
            uid = user.id
            invoice = Invoice(
                invoice_number="PROCESS",
                title="Process chat",
                total_amount=1,
                currency="INR",
                status="draft",
                client_id=uid,
                created_by_id=uid,
            )
            db.add(invoice)
            db.commit()
            iid = invoice.id
        code = """
import asyncio,os,json
from pathlib import Path
from types import SimpleNamespace
from app.services.websocket_manager import WebSocketManager
async def main():
 manager=WebSocketManager();received=asyncio.Event()
 class Socket:
  application_state=SimpleNamespace(name='CONNECTED')
  async def send_json(self,data):Path(os.environ['RESULT']).write_text(json.dumps(data));received.set()
  async def close(self,**kwargs):pass
 await manager.connect(os.environ['INVOICE'],Socket(),os.environ['USER'],lambda:True)
 await manager.start()
 try:
  await asyncio.wait_for(manager.ready.wait(),10)
  Path(os.environ['READY']).write_text('ready')
  await asyncio.wait_for(received.wait(),15)
 finally:await manager.stop()
asyncio.run(main())
"""
        children = []
        try:
            for n in range(2):
                env = os.environ | {
                    "DATABASE_URL": url.render_as_string(hide_password=False),
                    "PYTHONPATH": str(Path(__file__).parents[1]),
                    "INVOICE": str(iid),
                    "USER": str(uid),
                    "RESULT": str(tmp_path / f"result-{n}.json"),
                    "READY": str(tmp_path / f"ready-{n}"),
                }
                children.append(
                    subprocess.Popen(
                        [sys.executable, "-c", code],
                        env=env,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                )
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline and not all(
                (tmp_path / f"ready-{n}").exists() for n in range(2)
            ):
                time.sleep(0.02)
            assert all((tmp_path / f"ready-{n}").exists() for n in range(2))
            with Session(engine) as db:
                send_message(
                    db,
                    MessageCreate(invoice_id=iid, content="Committed process delivery"),
                    actor=Actor(uid),
                )
            for child in children:
                _, error = child.communicate(timeout=15)
                assert child.returncode == 0, error.decode()
            one = json.loads((tmp_path / "result-0.json").read_text())
            two = json.loads((tmp_path / "result-1.json").read_text())
            assert one == two and one["content"] == "Committed process delivery"
        finally:
            for child in children:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)
