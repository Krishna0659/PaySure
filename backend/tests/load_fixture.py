"""Loopback-only browser fixture extension. Never imported by the packaged API."""
import hashlib
import hmac
import json
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.policy import Actor
from app.models import Invoice, Milestone, PaymentInbox, User
from app.schemas.payment import PaymentOrderCreate
from app.services.accounting import project_balance
from app.services.payment_service import create_payment_order
from app.services import payment_inbox


def install(app, engine):
    if (settings.APP_ENV != "test" or engine.url.host != "127.0.0.1"
            or not engine.url.database.startswith("paysure_test_migration_")
            or settings.RAZORPAY_KEY_ID != "rzp_test_browser"):
        raise RuntimeError("Require isolated browser fixture")
    settings.RAZORPAY_WEBHOOK_SECRET = "fixture-inbox-only"
    rows = []
    with Session(engine) as db:
        client = db.query(User).filter_by(clerk_id="browser_client").one().id
        freelancer = db.query(User).filter_by(clerk_id="browser_freelancer").one().id
        for n in range(40):
            iid, mid = UUID(int=1000+n), UUID(int=2000+n)
            db.add(Invoice(id=iid, invoice_number=f"LAB-{n}", title="Synthetic",
                           currency="INR", total_amount=100, status="sent",
                           client_id=client, created_by_id=client, freelancer_id=freelancer))
            db.flush()
            db.add(Milestone(id=mid, invoice_id=iid, order=1, amount=100,
                             status="pending", title="Allocation"))
            db.commit()
            order = create_payment_order(db, PaymentOrderCreate(invoice_id=iid, amount=100),
                                         actor=Actor(client))
            ref = order["razorpay_order_id"]
            entity = dict(id="pay_"+ref, order_id=ref, amount=10000,
                          currency="INR", status="captured", captured=True)
            body = json.dumps({"event":"payment.captured",
                               "payload":{"payment":{"entity":entity}}}, sort_keys=True)
            signature = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(),
                                 body.encode(), hashlib.sha256).hexdigest()
            event = f"fixture-{n}"
            payment_inbox.accept_event(db, body.encode(), signature, event)
            if not payment_inbox.run_once(db) or project_balance(db, iid) != 10000:
                raise RuntimeError("Capture failed")
            rows.append(dict(mid=str(mid), body=body, signature=signature, event=event))
    @app.get("/test-load")
    def load():
        return rows

    @app.get("/test-outcomes")
    def outcomes():
        with Session(engine) as db:
            return dict(remaining=[project_balance(db, UUID(int=1000+n)) for n in range(40)],
                        done=db.query(PaymentInbox).filter_by(status="done").count(),
                        inbox=db.query(PaymentInbox).count(),
                        released=db.query(Milestone).filter_by(status="released").count(),
                        approved=db.query(Milestone).filter_by(status="approved").count())
