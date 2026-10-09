import uuid,asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session
from app.core.policy import Actor
from app.schemas.message import MessageCreate
from app.services.message_service import send_message
from app.models import Message,User,Invoice
from app.core.config import settings
from tests.test_milestone1_security import project,authenticated_socket
from tests.db_support import temporary_database,migrate

@pytest.mark.parametrize('url',['javascript:alert(1)','data:text/html,hello','http://example.com','https://user:pass@example.com','//example.com'])
def test_attachment_protocols_rejected(url):
    with pytest.raises(ValidationError):MessageCreate(invoice_id=uuid.uuid4(),content='link',file_url=url)

@pytest.mark.parametrize('payload',[[],None,{}, {'content':1},{'content':'a','role':'admin'}])
def test_malformed_socket_frame_does_not_crash(security_client,signer,project,db,payload):
    token=signer()['Authorization'].split()[1]
    with authenticated_socket(security_client,f'/api/v1/ws/chat/{project[0].id}',token) as ws:
        ws.send_json(payload)
        assert 'error' in ws.receive_json()
        ws.send_json({'content':'valid after malformed'})
        assert ws.receive_json()['content']=='valid after malformed'
    assert db.query(Message).count()==1

def test_per_user_quota_and_size(db,project,client_user):
    actor=Actor(client_user.id)
    for n in range(30):send_message(db,MessageCreate(invoice_id=project[0].id,content=str(n)),actor=actor)
    with pytest.raises(HTTPException) as exc:send_message(db,MessageCreate(invoice_id=project[0].id,content='excess'),actor=actor)
    assert exc.value.status_code==429 and db.query(Message).count()==30
    with pytest.raises(ValidationError):MessageCreate(invoice_id=project[0].id,content='a'*8001)

@pytest.mark.asyncio
async def test_independent_worker_managers_receive_committed_postgres_message(monkeypatch):
    from app.services.websocket_manager import WebSocketManager
    from app.db import session as db_module
    with temporary_database() as (url,engine):
        migrate(url)
        monkeypatch.setattr(settings,'DATABASE_URL',url.render_as_string(hide_password=False))
        monkeypatch.setattr(db_module,'SessionLocal',lambda:Session(engine))
        with Session(engine) as db:
            user=User(clerk_id='chat-fixture',email='chat@example.invalid',full_name='Fixture',role='client',is_active=True,is_onboarded=True,is_verified=True);db.add(user);db.flush()
            invoice=Invoice(invoice_number='CHAT',title='Shared chat',total_amount=1,currency='INR',status='draft',client_id=user.id,created_by_id=user.id);db.add(invoice);db.commit()
            user_id=user.id;invoice_id=invoice.id
        class Socket:
            application_state=SimpleNamespace(name='CONNECTED')
            def __init__(self):self.messages=[];self.received=asyncio.Event()
            async def send_json(self,data):self.messages.append(data);self.received.set()
            async def close(self,**kwargs):pass
        one,two=WebSocketManager(),WebSocketManager()
        first,second=Socket(),Socket()
        await one.connect(str(invoice_id),first,str(user_id),lambda:True)
        await two.connect(str(invoice_id),second,str(user_id),lambda:True)
        await one.start();await two.start()
        try:
            await asyncio.wait_for(asyncio.gather(one.ready.wait(),two.ready.wait()),5)
            with Session(engine) as db:
                send_message(db,MessageCreate(invoice_id=invoice_id,content='Committed cross-worker message'),actor=Actor(user_id),realtime_origin=one.instance_id)
            await asyncio.wait_for(second.received.wait(),5)
            assert second.messages[0]['content']=='Committed cross-worker message'
            assert first.messages==[] # originating worker uses its local broadcast
        finally:
            await one.stop();await two.stop()
