from app.models import Message
from app.schemas.message import MessageResponse
from app.core.policy import invoice_for, atomic_command


@atomic_command
def send_message(db, data, *, actor=None, realtime_origin=None):
    invoice = invoice_for(db, data.invoice_id, actor, "participant", lock=True)
    from app.schemas.message import MessageCreate
    data=MessageCreate.model_validate(data.model_dump())
    from app.core.quotas import consume
    consume(db,f"chat:{actor.user_id}",limit=30)
    message = Message(
        invoice_id=data.invoice_id,
        sender_id=actor.user_id,
        content=data.content,
        file_url=data.file_url,
        file_name=data.file_name,
    )
    db.add(message)
    db.flush()
    from app.services.durable_work import enqueue
    recipient=invoice.freelancer_id if actor.user_id==invoice.client_id else invoice.client_id
    enqueue(db,invoice,recipient,f'chat:{message.id}','new project message')
    from sqlalchemy import text
    import json
    db.execute(text("SELECT pg_notify('paysure_chat', :payload)"), {'payload':json.dumps({'invoice_id':str(invoice.id),'message_id':str(message.id),'origin':realtime_origin})})
    return message


def get_messages_for_invoice(db, invoice_id, *, actor=None):
    invoice_for(db, invoice_id, actor)
    return (
        db.query(Message)
        .filter(Message.invoice_id == invoice_id)
        .order_by(Message.created_at)
        .all()
    )


def enrich_message_response(msg):
    return MessageResponse(
        id=msg.id,
        invoice_id=msg.invoice_id,
        sender_id=msg.sender_id,
        sender_name=msg.sender.full_name if msg.sender else None,
        sender_role=msg.sender.role.value if msg.sender else None,
        content=msg.content,
        file_url=msg.file_url,
        file_name=msg.file_name,
        created_at=msg.created_at,
    )
