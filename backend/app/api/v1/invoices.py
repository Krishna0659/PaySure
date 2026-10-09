import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.policy import get_actor
from app.schemas.invoice import (
    InvoiceCreate,
    InvoiceUpdate,
    InvoiceResponse,
    InvoiceDetailResponse,
    AssignFreelancer,
)
from app.schemas.amendment import AmendmentCreate, AmendmentResponse
from app.schemas.escrow import EscrowResponse
from app.services import invoice_service as service
from app.services.escrow_service import fund_from_wallet
from app.utils.response import success_response

router = APIRouter(prefix="/invoices", tags=["Invoices"])


from app.schemas.invoice import ProjectCreate

@router.post('/project',status_code=201)
def create_project(data:ProjectCreate,db:Session=Depends(get_db),actor=Depends(get_actor)):
    return success_response(data=InvoiceResponse.model_validate(service.create_project(db,data,actor=actor)))

@router.post("/", status_code=201)
def create_new_invoice(
    data: InvoiceCreate, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=InvoiceResponse.model_validate(
            service.create_invoice(db, data, actor=actor)
        )
    )


@router.get("/")
def list_my_invoices(db: Session = Depends(get_db), actor=Depends(get_actor)):
    return success_response(
        data=[
            InvoiceResponse.model_validate(i)
            for i in service.get_invoices_for_user(db, actor=actor)
        ]
    )


@router.get("/{invoice_id}")
def get_invoice(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    invoice = service.get_invoice_by_id(db, invoice_id, actor=actor)
    enriched = InvoiceDetailResponse.model_validate(invoice).model_dump()
    for role in ("client", "freelancer"):
        user = getattr(invoice, role)
        enriched[role + "_name"] = user.full_name if user else None
        enriched[role + "_email"] = user.email if user else None
    enriched["escrow"] = (
        EscrowResponse.model_validate(invoice.escrow).model_dump()
        if invoice.escrow
        else None
    )
    return success_response(data=enriched)


@router.put("/{invoice_id}")
def update_existing_invoice(
    invoice_id: uuid.UUID,
    data: InvoiceUpdate,
    db: Session = Depends(get_db),
    actor=Depends(get_actor),
):
    return success_response(
        data=InvoiceResponse.model_validate(
            service.update_invoice(db, invoice_id, data, actor=actor)
        )
    )


@router.delete("/{invoice_id}")
def delete_invoice(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    service.delete_invoice(db, invoice_id, actor=actor)


@router.post("/{invoice_id}/send")
def send(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=InvoiceResponse.model_validate(
            service.send_invoice(db, invoice_id, actor=actor)
        )
    )


@router.post("/{invoice_id}/assign")
def assign(
    invoice_id: uuid.UUID,
    data: AssignFreelancer,
    db: Session = Depends(get_db),
    actor=Depends(get_actor),
):
    return success_response(
        data=InvoiceResponse.model_validate(
            service.assign_freelancer(db, invoice_id, data.freelancer_id, actor=actor)
        )
    )


@router.post("/{invoice_id}/cancel")
def cancel(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=InvoiceResponse.model_validate(
            service.cancel_invoice(db, invoice_id, actor=actor)
        )
    )


@router.post("/{invoice_id}/terminate")
def terminate(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    service.terminate_invoice(db, invoice_id, actor=actor)


@router.post("/{invoice_id}/fund")
def fund(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=InvoiceResponse.model_validate(
            fund_from_wallet(db, invoice_id, actor=actor)
        )
    )


@router.get("/{invoice_id}/amendments")
def amendments(
    invoice_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=[
            AmendmentResponse.model_validate(a)
            for a in service.get_amendments(db, invoice_id, actor=actor)
        ]
    )


@router.post("/{invoice_id}/amendments", status_code=201)
def propose_amendment(
    invoice_id: uuid.UUID,
    data: AmendmentCreate,
    db: Session = Depends(get_db),
    actor=Depends(get_actor),
):
    return success_response(
        data=AmendmentResponse.model_validate(
            service.propose_amendment(db, invoice_id, data, actor=actor)
        )
    )


@router.post("/amendments/{amendment_id}/accept")
def accept_amendment(
    amendment_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=AmendmentResponse.model_validate(
            service.decide_amendment(db, amendment_id, accept=True, actor=actor)
        )
    )


@router.post("/amendments/{amendment_id}/reject")
def reject_amendment(
    amendment_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(get_actor)
):
    return success_response(
        data=AmendmentResponse.model_validate(
            service.decide_amendment(db, amendment_id, accept=False, actor=actor)
        )
    )

@router.get('/{invoice_id}/accounting')
def accounting(invoice_id:uuid.UUID,db:Session=Depends(get_db),actor=Depends(get_actor)):
    from app.services.financial_view import project_view
    return success_response(project_view(db,invoice_id,actor=actor))
