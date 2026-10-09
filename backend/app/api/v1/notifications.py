import uuid
from fastapi import APIRouter, Depends
from pydantic import Field
from app.schemas.command import CommandModel
from app.core.policy import get_actor, actor_user, invoice_for
from app.db.session import get_db
from app.models import NotificationOutbox, AgreementPolicy, DurableJob
from app.services import durable_work as service
from app.utils.response import success_response
router=APIRouter(tags=['Notifications and policy'])
class PolicyAcceptance(CommandModel):
    version:str=Field(min_length=1,max_length=40)

@router.get('/invoices/{invoice_id}/approval-policy')
def policy(invoice_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    invoice_for(db,invoice_id,actor)
    return success_response({'offered_version':service.POLICY_VERSION,'offered_terms':service.policy_terms(),'acceptance':db.get(AgreementPolicy,invoice_id),'jobs':db.query(DurableJob).filter(DurableJob.payload['invoice_id'].astext==str(invoice_id)).all()})

@router.post('/invoices/{invoice_id}/approval-policy/accept')
def accept(invoice_id:uuid.UUID,data:PolicyAcceptance,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.accept_policy(db,invoice_id,data.version,actor=actor))

@router.get('/notifications')
def notifications(db=Depends(get_db),actor=Depends(get_actor)):
    user=actor_user(db,actor)
    return success_response(db.query(NotificationOutbox).filter_by(recipient_id=user.id).order_by(NotificationOutbox.created_at.desc()).limit(100).all())

@router.post('/notifications/{notification_id}/read')
def read(notification_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.acknowledge(db,notification_id,actor=actor))
