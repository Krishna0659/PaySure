import asyncio,json,uuid
from types import SimpleNamespace
from pydantic import ValidationError
from fastapi import APIRouter,WebSocket,WebSocketDisconnect,Depends,HTTPException
from app.db.session import get_db
from app.core.config import settings
from app.core.policy import Actor,invoice_for
from app.core.security import decode_clerk_token,resolve_identity
from app.schemas.message import MessageCreate
from app.services.message_service import send_message,enrich_message_response
from app.services.websocket_manager import manager,auth_close_code
router=APIRouter()

@router.websocket('/ws/chat/{invoice_id}')
async def chat_websocket(websocket:WebSocket,invoice_id:uuid.UUID,db=Depends(get_db)):
    origin=websocket.headers.get('origin')
    if websocket.query_params.get('token') or (origin and origin not in settings.allowed_origins_list):
        await websocket.close(code=4003,reason='Disallowed connection origin or URL credential');return
    await websocket.accept()
    try:
        frame=await asyncio.wait_for(websocket.receive_text(),timeout=10)
        if len(frame.encode())>16384:raise ValueError('Oversized authentication frame')
        auth=json.loads(frame)
        if not isinstance(auth,dict) or set(auth)!={'type','token'} or auth['type']!='authenticate' or not isinstance(auth['token'],str):raise ValueError('Authentication frame required')
        token=auth['token']
        claims=decode_clerk_token(token);user=resolve_identity(db,claims,provision=False)
        user_id=user.id
        invoice_for(db,invoice_id,Actor(user_id,claims),'participant')
        db.rollback()
    except (HTTPException,ValueError,TypeError,asyncio.TimeoutError) as error:
        await websocket.close(code=auth_close_code(error) if isinstance(error,HTTPException) else 4001,reason='Authentication failed');return
    except WebSocketDisconnect:return

    def revalidate():
        db.rollback();db.expire_all()
        claims=decode_clerk_token(token);fresh=resolve_identity(db,claims,provision=False)
        invoice_for(db,invoice_id,Actor(fresh.id,claims),'participant')
        identity=SimpleNamespace(id=fresh.id)
        db.rollback()
        return identity

    await manager.connect(str(invoice_id),websocket,str(user_id),revalidate)
    await websocket.send_json({'type':'authenticated'})
    try:
        while True:
            try:
                frame=await asyncio.wait_for(websocket.receive_text(),timeout=30)
            except asyncio.TimeoutError:
                revalidate();continue
            revalidate()
            from app.core.quotas import consume
            consume(db,f'chat-frame:{user_id}',limit=60)
            db.commit()
            if len(frame.encode())>16384:
                await websocket.close(code=1009,reason='Message exceeds limit');return
            try:
                payload=json.loads(frame)
                if not isinstance(payload,dict):raise ValueError('Object required')
                if 'invoice_id' in payload:raise ValueError('Room is server controlled')
                data=MessageCreate(invoice_id=invoice_id,**payload)
                message=send_message(db,data,actor=Actor(user_id,decode_clerk_token(token)),realtime_origin=manager.instance_id)
                response=enrich_message_response(message).model_dump(mode='json')
                db.rollback()
                await manager.broadcast(str(invoice_id),response)
            except (ValueError,ValidationError,TypeError):
                await websocket.send_json({'error':'Invalid message or attachment URL'})
            except HTTPException as error:
                if error.status_code in (401,403):raise
                await websocket.send_json({'error':str(error.detail)})
    except HTTPException as error:
        await websocket.close(code=auth_close_code(error),reason='Session no longer authorized')
    except WebSocketDisconnect:pass
    finally:
        manager.disconnect(str(invoice_id),websocket)
        db.rollback()
