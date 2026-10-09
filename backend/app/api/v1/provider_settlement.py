import uuid
from typing import Literal
from pydantic import Field
from fastapi import APIRouter,Depends
from app.schemas.command import CommandModel
from app.core.policy import get_actor,invoice_for
from app.db.session import get_db
from app.models import SettlementIntent
from app.services import provider_settlement as service
from app.utils.response import success_response
router=APIRouter(tags=['Provider settlement'])
class BeneficiaryBody(CommandModel):
    account_reference:str=Field(pattern=r'^acc_[A-Za-z0-9]+$',max_length=255)
class IntentBody(CommandModel):
    kind:Literal['transfer','refund']
    amount_paise:int=Field(strict=True,gt=0,le=100000000)
    idempotency_key:str=Field(min_length=10,max_length=100)
@router.post('/users/me/beneficiary')
def beneficiary(data:BeneficiaryBody,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.register_beneficiary(db,data.account_reference,actor=actor))
@router.post('/invoices/{invoice_id}/settlements')
def reserve(invoice_id:uuid.UUID,data:IntentBody,db=Depends(get_db),actor=Depends(get_actor)):
    item=service.reserve(db,invoice_id,data.kind,data.amount_paise,data.idempotency_key,actor=actor)
    return success_response(item)
@router.get('/invoices/{invoice_id}/settlements')
def view(invoice_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    invoice_for(db,invoice_id,actor)
    return success_response(db.query(SettlementIntent).filter_by(invoice_id=invoice_id).all())
