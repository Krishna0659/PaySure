import uuid
from pydantic import Field
from fastapi import APIRouter, Depends
from app.schemas.command import CommandModel
from app.core.policy import get_actor, invoice_for
from app.db.session import get_db
from app.services import settlement_service as settlement, dispute_service as disputes
from app.models import SettlementDecision, ExitRequest
from app.utils.response import success_response
router=APIRouter(tags=['Project history'])

class TextBody(CommandModel):
    content: str=Field(min_length=1,max_length=20000)

class ExitBody(CommandModel):
    awards: dict[str,int]=Field(max_length=100)

@router.get('/invoices/{invoice_id}/history')
def history(invoice_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(settlement.history(db,invoice_id,actor))

@router.get('/invoices/{invoice_id}/decisions')
def decisions(invoice_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    invoice_for(db,invoice_id,actor)
    return success_response(db.query(SettlementDecision).filter_by(invoice_id=invoice_id).all())

@router.get('/invoices/{invoice_id}/exits')
def exits(invoice_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    invoice_for(db,invoice_id,actor)
    return success_response(db.query(ExitRequest).filter_by(invoice_id=invoice_id).all())

@router.post('/invoices/{invoice_id}/exits')
def propose(invoice_id:uuid.UUID,data:ExitBody,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(settlement.request_exit(db,invoice_id,data.awards,actor=actor))

@router.post('/exits/{request_id}/accept')
def accept(request_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(settlement.accept_exit(db,request_id,actor=actor))

@router.post('/invoices/{invoice_id}/abandonment-notice')
def notice(invoice_id:uuid.UUID,data:TextBody,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(settlement.abandonment_notice(db,invoice_id,data.content,actor=actor))

@router.post('/disputes/{dispute_id}/evidence')
def evidence(dispute_id:uuid.UUID,data:TextBody,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(disputes.case_evidence(db,dispute_id,data.content,actor=actor))

@router.post('/disputes/{dispute_id}/appeal')
def appeal(dispute_id:uuid.UUID,data:TextBody,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(disputes.appeal_case(db,dispute_id,data.content,actor=actor))
