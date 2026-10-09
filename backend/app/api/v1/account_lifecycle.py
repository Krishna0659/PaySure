import uuid
from fastapi import APIRouter,Depends
from app.core.policy import get_actor,actor_user
from app.db.session import get_db
from app.models import ClosureRequest
from app.services import account_lifecycle as service
from app.utils.response import success_response
router=APIRouter(tags=['Account protection'])
@router.post('/account/export')
def export(db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.export_account(db,actor=actor))
@router.post('/account/closure')
def request(db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.request_closure(db,actor=actor))
@router.get('/account/closure')
def view(db=Depends(get_db),actor=Depends(get_actor)):
    user=actor_user(db,actor)
    return success_response(db.query(ClosureRequest).filter_by(user_id=user.id).first())
@router.post('/admin/users/{user_id}/complete-closure')
def complete(user_id:uuid.UUID,db=Depends(get_db),actor=Depends(get_actor)):
    return success_response(service.complete_closure(db,user_id,actor=actor))
