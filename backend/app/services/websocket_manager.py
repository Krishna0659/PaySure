from fastapi import WebSocket, HTTPException
from typing import Callable
import logging
import uuid
import asyncio
import json
import select

logger = logging.getLogger(__name__)


def auth_close_code(exc: Exception) -> int:
    if isinstance(exc, HTTPException):
        if exc.status_code == 403:
            return 4003  # Disabled account / insufficient authentication; do not retry.
        if exc.status_code == 401:
            return 4001  # Client may obtain a fresh short-lived session token.
    return 1013  # Temporary verifier/database failure; no content is delivered.


class WebSocketManager:
    def __init__(self):
        self.instance_id=uuid.uuid4().hex
        self._listener_task=None
        self.ready=asyncio.Event()
        self._rooms: dict[str, list[WebSocket]] = {}
        self._user_map: dict[WebSocket, str] = {}
        self._authorization: dict[WebSocket, Callable[[], object]] = {}

    async def connect(
        self,
        invoice_id: str,
        ws: WebSocket,
        user_id: str,
        authorize: Callable[[], object],
    ) -> None:
        if ws.application_state.name != "CONNECTED":
            await ws.accept()
        if invoice_id not in self._rooms:
            self._rooms[invoice_id] = []
        self._rooms[invoice_id].append(ws)
        self._user_map[ws] = user_id
        self._authorization[ws] = authorize

    def disconnect(self, invoice_id: str, ws: WebSocket) -> None:
        room = self._rooms.get(invoice_id, [])
        if ws in room:
            room.remove(ws)
        if not room and invoice_id in self._rooms:
            del self._rooms[invoice_id]
        self._user_map.pop(ws, None)
        self._authorization.pop(ws, None)

    async def broadcast(self, invoice_id: str, message: dict) -> None:
        stale = []
        for ws in list(self._rooms.get(invoice_id, [])):
            try:
                # A connected user may have been disabled, unlinked, or expired.
                self._authorization[ws]()
            except Exception as exc:
                stale.append(ws)
                try:
                    await ws.close(
                        code=auth_close_code(exc),
                        reason="Authentication expired or disabled",
                    )
                except Exception:
                    pass
                continue
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(invoice_id, ws)

    def is_connected(self, invoice_id: str, user_id: str) -> bool:
        return any(
            self._user_map.get(ws) == user_id for ws in self._rooms.get(invoice_id, [])
        )

    async def listen(self):
        import psycopg2
        from app.core.config import settings
        from app.db.session import SessionLocal
        from app.models import Message
        from app.services.message_service import enrich_message_response
        while True:
            connection=None
            try:
                connection=await asyncio.to_thread(psycopg2.connect,settings.DATABASE_URL)
                connection.autocommit=True
                with connection.cursor() as cursor:cursor.execute('LISTEN paysure_chat')
                self.ready.set()
                while True:
                    ready=await asyncio.to_thread(select.select,[connection],[],[],1)
                    if not ready[0]:continue
                    connection.poll()
                    while connection.notifies:
                        payload=json.loads(connection.notifies.pop(0).payload)
                        if payload.get('origin')==self.instance_id:continue
                        if payload['invoice_id'] not in self._rooms:continue
                        with SessionLocal() as db:
                            message=db.get(Message,uuid.UUID(payload['message_id']))
                            if not message or str(message.invoice_id)!=payload['invoice_id']:continue
                            response=enrich_message_response(message).model_dump(mode='json')
                        await self.broadcast(payload['invoice_id'],response)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning('Chat subscription unavailable; persisted messages remain available')
                await asyncio.sleep(2)
            finally:
                if connection:connection.close()

    async def start(self):
        self._listener_task=asyncio.create_task(self.listen())

    async def stop(self):
        if self._listener_task:
            self._listener_task.cancel()
            try:await self._listener_task
            except asyncio.CancelledError:pass
        for invoice_id,room in list(self._rooms.items()):
            for ws in list(room):
                try:await ws.close(code=1012,reason='Server restarting')
                except Exception:pass
                self.disconnect(invoice_id,ws)


manager = WebSocketManager()
