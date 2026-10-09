"""Razorpay Route transport. No local/mock fallback; tests inject their own adapter."""
from fastapi import HTTPException
from app.core.config import settings
from app.core.money import require_money_enabled
from app.services.payment_service import get_razorpay_client


def require_settlement(db=None):
    require_money_enabled('provider settlement', db=db)
    if not settings.ROUTE_SETTLEMENT_APPROVED or not settings.ROUTE_APPROVAL_REF:
        raise HTTPException(503,'Approved Route operating model and partner reference required')

class RazorpayRoute:
    def __init__(self):
        self.client=get_razorpay_client(read_only=True)

    def beneficiary(self,reference):
        return self.client.account.fetch(reference)

    def create(self,request):
        require_settlement()
        notes={'paysure_intent':request['id']}
        if request['kind']=='refund':
            return self.client.payment.refund(request['payment'],{'amount':request['amount'],'notes':notes},headers={'X-Refund-Idempotency':request['id']})
        response=self.client.payment.transfer(request['payment'],{'transfers':[{'account':request['beneficiary'],'amount':request['amount'],'currency':'INR','notes':notes,'on_hold':False}]})
        items=response.get('items',[])
        if len(items)!=1:raise RuntimeError('Ambiguous transfer response')
        return items[0]

    def reconcile(self,request):
        if request['reference']:
            if request['kind']=='refund':return self.client.refund.fetch(request['reference'])
            return self.client.transfer.fetch(request['reference'])
        collection=(self.client.payment.fetch_multiple_refund(request['payment']) if request['kind']=='refund' else self.client.payment.transfers(request['payment']))
        items=[item for item in collection.get('items',[]) if item.get('notes',{}).get('paysure_intent')==request['id']]
        if len(items)!=1:raise RuntimeError('Outcome remains unknown; do not retry creation')
        return items[0]
