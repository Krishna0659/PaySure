import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.invoice import MarketplaceResponse
from app.services.invoice_service import list_marketplace, get_marketplace_project
from app.utils.response import success_response

router = APIRouter(prefix="/marketplace", tags=["Marketplace"])


@router.get("/")
def listing(db: Session = Depends(get_db)):
    return success_response(
        data=[MarketplaceResponse.model_validate(i) for i in list_marketplace(db)]
    )


@router.get("/{invoice_id}")
def project(invoice_id: uuid.UUID, db: Session = Depends(get_db)):
    return success_response(
        data=MarketplaceResponse.model_validate(get_marketplace_project(db, invoice_id))
    )
