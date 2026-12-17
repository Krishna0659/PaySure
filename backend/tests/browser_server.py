"""Local browser fixture server. Never packaged/deployed with app* runtime."""
import os,time,uuid
from types import SimpleNamespace
from tests.db_support import temporary_database,migrate
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization


def run():
    with temporary_database() as (url,engine):
        os.environ['DATABASE_URL']=url.render_as_string(hide_password=False)
        os.environ['APP_ENV']='test';os.environ['DEBUG']='false';os.environ['SECRET_KEY']='browser-only-secret'
        from app.core.config import settings
        settings.DATABASE_URL=os.environ['DATABASE_URL'];settings.DEBUG=False
        settings.HTTP_IP_LIMIT=10000;settings.HTTP_IDENTITY_LIMIT=10000 # Quotas have separate controlled tests; browser identity fetches add requests.
        settings.CLERK_ISSUER='https://trusted.browser.example';settings.CLERK_JWKS_URL=settings.CLERK_ISSUER+'/.well-known/jwks.json';settings.CLERK_AUTHORIZED_PARTIES='http://127.0.0.1:58111'
        settings.ALLOWED_ORIGINS='http://127.0.0.1:58111';settings.RAZORPAY_KEY_ID='rzp_test_browser';settings.RAZORPAY_KEY_SECRET='browser-test-secret';settings.LIVE_MONEY_ENABLED=True;settings.PAYMENT_OPERATING_MODEL_APPROVED=True;settings.PAYMENT_OPERATING_MODEL_APPROVAL_REF='TEST ONLY'
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public=jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(),as_dict=True);public.update(kid='browser',use='sig',alg='RS256')
        from app.core import security
        security._fetch_jwks=lambda url:{'browser':public}
        migrate(url)
        from sqlalchemy.orm import Session
        from app.models import User
        with Session(engine) as db:
            for role in ('client','freelancer','admin'):
                db.add(User(clerk_id='browser_'+role,email=role+'@example.com',full_name='Browser '+role,role=role,is_onboarded=True,is_active=True,is_verified=True))
            db.commit()
        # Test-owned provider transport; production verifier still validates signatures.
        orders={}
        def create(payload):
            ref=f'order_fixture_{len(orders):012d}' if os.environ.get('PAYSURE_LOAD_FIXTURE') == '1' else 'order_'+uuid.uuid4().hex;orders[ref]={**payload,'id':ref};return orders[ref]
        def fetch(ref):
            order=ref.removeprefix('pay_');return {**orders[order],'id':ref,'order_id':order,'status':'captured','captured':True}
        import sys
        sys.modules['razorpay']=SimpleNamespace(Client=lambda **kwargs:SimpleNamespace(order=SimpleNamespace(create=create),payment=SimpleNamespace(fetch=fetch)))
        from app.main import app
        from fastapi import HTTPException
        @app.get('/test-invariants')
        def invariant_snapshot():
            from app.services.operations import metrics
            from app.models import Invoice, Milestone
            with Session(engine) as db:
                values = metrics(db)
                return {"invoices": db.query(Invoice).count(),
                        "milestones": db.query(Milestone).count(),
                        "alarms": sum(values[k] for k in (
                            "unbalanced_operations", "negative_protected_accounts",
                            "escrow_state_drift", "reconciliation_open"))}

        @app.get('/test-token/{role}')
        def token(role:str):
            if role not in ('client','freelancer','admin'):raise HTTPException(404)
            now=int(time.time())
            return {'token':jwt.encode({'sub':'browser_'+role,'iss':settings.CLERK_ISSUER,'iat':now,'nbf':now-1,'exp':now+300,'v':2,'sid':'browser','azp':'http://127.0.0.1:58111','fva':[0,0]},private,algorithm='RS256',headers={'kid':'browser'})}
        if os.environ.get("PAYSURE_LOAD_FIXTURE") == "1":
            from tests.load_fixture import install
            install(app, engine)
        import uvicorn
        uvicorn.run(app,host='127.0.0.1',port=58110,log_level='warning',access_log=False)

if __name__=='__main__':run()
