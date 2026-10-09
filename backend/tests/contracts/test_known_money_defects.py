from app.core.policy import Actor
from fastapi import HTTPException

"""Repaired financial contracts, reported separately from infrastructure checks.

No expected-failure allowance remains. Every invariant must pass.
"""

from decimal import Decimal
import pytest
from app.models import (
    Invoice,
    InvoiceStatus,
    Escrow,
    EscrowStatus,
    Milestone,
    MilestoneStatus,
)
from app.services.escrow_service import release_milestone_payment, refund_escrow


class KnownMoneyInvariantFailure(AssertionError):
    """Only an explicitly identified final business invariant may be expected."""


pytestmark = [
    pytest.mark.application_defect,
    pytest.mark.usefixtures("payment_provider"),
]


@pytest.fixture
def funded(db, client_user, freelancer_user):
    invoice = Invoice(
        invoice_number="CONTRACT-001",
        title="Local contract fixture",
        client_id=client_user.id,
        freelancer_id=freelancer_user.id,
        total_amount=Decimal("100.00"),
        currency="INR",
        status=InvoiceStatus.in_progress,
    )
    db.add(invoice)
    db.flush()
    escrow = Escrow(
        invoice_id=invoice.id,
        total_amount=Decimal("100.00"),
        released_amount=0,
        refunded_amount=0,
        currency="INR",
        status=EscrowStatus.funded,
    )
    db.add(escrow)
    db.commit()
    return invoice, escrow


def test_release_cannot_exceed_funded_escrow(db, funded, client_user):
    invoice, escrow = funded
    milestone = Milestone(
        invoice_id=invoice.id,
        title="Inflated approved milestone",
        amount=Decimal("150.00"),
        order=1,
        status=MilestoneStatus.approved,
    )
    db.add(milestone)
    db.commit()
    from app.core.policy import atomic_command
    from app.services.accounting import post
    @atomic_command
    def verified_fixture(db):
        post(db, 'fixture-funding', str(invoice.id), [('clearing:test','clearing',-10000),(f'escrow:{invoice.id}','escrow',10000)])
    verified_fixture(db)
    with pytest.raises(HTTPException) as denied:
        release_milestone_payment(db, milestone.id, actor=Actor(client_user.id))
    assert denied.value.status_code == 409
    db.refresh(escrow)
    assert escrow.released_amount == 0


def test_arbitrary_negative_refund_is_no_longer_an_entry_point(db, funded, client_user):
    invoice, escrow = funded
    with pytest.raises(HTTPException) as exc:
        refund_escrow(db, invoice.id, -10, actor=Actor(client_user.id))
    assert exc.value.status_code == 403
    db.refresh(escrow)
    assert escrow.refunded_amount == 0
