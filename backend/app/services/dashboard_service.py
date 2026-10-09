# app/services/dashboard_service.py
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from app.models.invoice import Invoice, InvoiceStatus
from app.models.milestone import Milestone, MilestoneStatus
from app.models.payment import Payment, PaymentStatus, PaymentType
from app.models.user import User, UserRole

def format_currency(amount: float) -> str:
    """Format float into INR currency string eg. ₹84,000"""
    return f"₹{amount:,.0f}"

def get_dashboard_data(db: Session, user: User) -> dict:
    role = user.role
    
    # Base queries for visibility
    if role == UserRole.freelancer:
        invoice_query = db.query(Invoice).filter(Invoice.freelancer_id == user.id)
    else:
        invoice_query = db.query(Invoice).filter(Invoice.client_id == user.id)

    # 1. Earned Entitlements / Earned Entitlements (from captured release payments)
    # Get all invoices for user
    user_invoice_ids = [i.id for i in invoice_query.with_entities(Invoice.id).all()]
    
    # We find payments linked to these invoices through escrow
    # In a fully fleshed out escrow model, payment.escrow.invoice_id links back
    # For now, we simply query payments matching the user's invoice IDs
    # Since Escrow 1:1 Invoice, Escrow ID = Invoice ID or we join
    
    # Escrow logic in this app means invoice.escrow exists. 
    # But wait, Escrow id is not necessarily Invoice id. 
    # Let's join: Payment -> Escrow -> Invoice
    from app.models.escrow import Escrow
    
    from app.models import JournalOperation,JournalPosting
    from app.services.accounting import project_balance
    from app.core.amounts import rupees
    from app.services.financial_view import released_total
    total_released = rupees(released_total(db,user_invoice_ids))

    # 2. Active Projects
    active_invoices_count = invoice_query.filter(
        Invoice.status.in_([InvoiceStatus.funded, InvoiceStatus.in_progress])
    ).count()

    # 3. Pending/Awaiting Approval
    # Milestones that are submitted
    submitted_milestones_count = db.query(Milestone).filter(
        Milestone.invoice_id.in_(user_invoice_ids),
        Milestone.status == MilestoneStatus.submitted
    ).count()

    escrow_locked = rupees(sum(project_balance(db,i) for i in user_invoice_ids))

    # Build Stats Array
    stats = []
    if role == UserRole.freelancer:
        stats = [
            {"label": "Earned Entitlements", "value": format_currency(total_released), "sub": "Bank settlement shown separately"},
            {"label": "Active Projects", "value": str(active_invoices_count), "sub": "In progress"},
            {"label": "Pending Approval", "value": str(submitted_milestones_count), "sub": "Awaiting client"},
            {"label": "Escrow Locked", "value": format_currency(escrow_locked), "sub": "Verified project allocation"},
        ]
    else:
        stats = [
            {"label": "Escrow Balance", "value": format_currency(escrow_locked), "sub": "Verified project allocation"},
            {"label": "Active Projects", "value": str(active_invoices_count), "sub": "In progress"},
            {"label": "Awaiting Approval", "value": str(submitted_milestones_count), "sub": "Work submitted"},
            {"label": "Earned Entitlements", "value": format_currency(total_released), "sub": "Bank settlement shown separately"},
        ]

    # Get Lists (Latest 5)
    recent_invoices = invoice_query.order_by(Invoice.created_at.desc()).limit(5).all()
    
    recent_milestones = db.query(Milestone).filter(
        Milestone.invoice_id.in_(user_invoice_ids)
    ).order_by(Milestone.updated_at.desc()).limit(5).all()

    recent_payments = db.query(Payment).join(Escrow).filter(
        Escrow.invoice_id.in_(user_invoice_ids)
    ).order_by(Payment.created_at.desc()).limit(5).all()

    return {
        "stats": stats,
        "invoices": recent_invoices,
        "milestones": recent_milestones,
        "payments": recent_payments
    }
