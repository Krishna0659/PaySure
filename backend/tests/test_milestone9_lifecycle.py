import time
from datetime import datetime,timezone,timedelta
import pytest
from fastapi import HTTPException
from app.models import User,Invoice,CommercialTerms,SecurityEvent
from app.core.config import settings
from app.core.policy import Actor
from app.services import account_lifecycle as lifecycle,user_service
from tests.test_milestone6_settlements import funded
from tests.test_milestone5_payments import setup_payment

def mfa(user):return Actor(user.id,{'sub':user.clerk_id,'v':2,'iat':int(time.time()),'fva':[0,0]})

def test_funded_account_closure_preserves_obligations(db,funded,client_user,admin_user):
    closure=lifecycle.request_closure(db,actor=mfa(client_user))
    assert closure.status=='blocked' and closure.blockers
    with pytest.raises(HTTPException):lifecycle.complete_closure(db,client_user.id,actor=mfa(admin_user))
    with pytest.raises(HTTPException):user_service.delete_user(db,client_user.id)
    assert db.get(User,client_user.id).is_active
    assert db.get(Invoice,funded[0]) is not None

def test_closure_needs_approved_elapsed_retention_and_keeps_tombstone(db,client_user,admin_user,monkeypatch):
    actor=mfa(client_user);admin=mfa(admin_user);user_id=client_user.id;clerk_id=client_user.clerk_id
    item=lifecycle.request_closure(db,actor=actor)
    with pytest.raises(HTTPException):lifecycle.complete_closure(db,user_id,actor=admin)
    monkeypatch.setattr(settings,'PRIVACY_RETENTION_APPROVED',True)
    monkeypatch.setattr(settings,'PRIVACY_RETENTION_APPROVAL_REF','TEST RETENTION POLICY')
    monkeypatch.setattr(settings,'PROFILE_RETENTION_DAYS',1)
    item=lifecycle.request_closure(db,actor=actor)
    with pytest.raises(HTTPException):lifecycle.complete_closure(db,user_id,actor=admin)
    item.eligible_after=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
    lifecycle.complete_closure(db,user_id,actor=admin)
    user=db.get(User,user_id)
    assert not user.is_active and user.clerk_id==clerk_id and user.phone is None
    assert user.email.endswith('@example.com') and user.full_name=='Closed account'
    from app.schemas.user import AdminUserUpdate
    with pytest.raises(HTTPException):user_service.update_user(db,user_id,AdminUserUpdate(is_active=True),actor_id=admin.user_id)
    assert db.query(SecurityEvent).filter_by(action='account.pseudonymized').count()==1

def test_export_requires_mfa_and_excludes_credentials(db,client_user):
    with pytest.raises(HTTPException):lifecycle.export_account(db,actor=Actor(client_user.id))
    result=lifecycle.export_account(db,actor=mfa(client_user))
    assert result['profile']['email']==client_user.email
    assert 'hashed_password' not in str(result) and 'clerk_id' not in str(result)


def test_committed_closure_response_is_not_empty(db, client_user, monkeypatch):
    from app.utils.response import success_response
    from app.services.account_lifecycle import request_closure
    from app.core.policy import Actor
    actor=mfa(client_user)
    result=success_response(request_closure(db,actor=actor))
    assert result['data']['status']=='retention_review'
    assert result['data']['blockers']==[]
