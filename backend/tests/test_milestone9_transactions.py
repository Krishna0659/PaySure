import pytest
from app.models import Invoice,Milestone,Wallet
from app.core.policy import Actor
from app.services.financial_view import user_view

def payload():
    return {'title':'Exact atomic project','total_amount':'0.29','milestones':[{'title':'A','amount':'0.10'},{'title':'B','amount':'0.19'}]}

def test_atomic_project_creation_and_exact_total(client,client_headers,db):
    response=client.post('/api/v1/invoices/project',headers=client_headers,json=payload())
    assert response.status_code==201,response.text
    assert response.json()['data']['status']=='sent'
    assert db.query(Invoice).count()==1 and db.query(Milestone).count()==2
    assert sum(int(m.amount*100) for m in db.query(Milestone))==29

def test_bad_total_never_creates_partial_project(client,client_headers,db):
    data=payload();data['total_amount']='0.30'
    response=client.post('/api/v1/invoices/project',headers=client_headers,json=data)
    assert response.status_code==400
    assert db.query(Invoice).count()==0 and db.query(Milestone).count()==0

def test_injected_second_milestone_failure_rolls_back_everything(client,client_headers,db,monkeypatch):
    from app.services import milestone_service
    original=milestone_service.create_milestone
    def fail_second(db,data,**kwargs):
        if data.order==2:raise RuntimeError('injected failure')
        return original(db,data,**kwargs)
    monkeypatch.setattr(milestone_service,'create_milestone',fail_second)
    response=client.post('/api/v1/invoices/project',headers=client_headers,json=payload())
    assert response.status_code==500
    assert db.query(Invoice).count()==0 and db.query(Milestone).count()==0

def test_unverified_cached_wallet_does_not_inflate_reporting(db,client_user):
    db.add(Wallet(user_id=client_user.id,balance=999999,escrow_balance=999999,currency='INR'));db.commit()
    view=user_view(db,actor=Actor(client_user.id))
    assert view['earned_available_paise']==0 and view['escrow_paise']==0
