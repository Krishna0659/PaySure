"""Real migrated schema. All candidate DDL is rolled back in a disposable DB."""
import json
from statistics import median
from sqlalchemy import text
from tests.db_support import temporary_database, migrate


def test_inbox_plan_comparison():
    with temporary_database() as (url, engine):
        migrate(url)
        query = """SELECT * FROM payment_inbox WHERE scope='fixture'
                   AND available_at<=now()
                   AND (status='pending' OR (status='processing' AND lease_until<now()))
                   ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1"""
        with engine.connect() as db:
            db.execute(text("""INSERT INTO payment_inbox
              (id,scope,event_id,body_hash,raw_body,signature,status,available_at,created_at)
              SELECT md5(n::text)::uuid,'fixture',n::text,repeat('a',64),
                     decode('00','hex'),repeat('b',64),
                     CASE WHEN n<=50000 THEN 'done' ELSE 'pending' END,
                     now()-interval '1 hour',now()-interval '1 day'+n*interval '1 second'
              FROM generate_series(1,51000) n"""))
            db.execute(text("ANALYZE payment_inbox"))
            def sample():
                plans = [db.scalar(text("EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) "+query))[0]
                         for _ in range(8)][1:]
                assert all(p["Plan"]["Actual Rows"] == 1 for p in plans)
                assert db.execute(text(query)).first().event_id == "50001"
                return dict(median_ms=median(p["Execution Time"] for p in plans),
                            median_hit_blocks=median(p["Plan"]["Shared Hit Blocks"] for p in plans),
                            candidate_used="lab_pending" in json.dumps(plans))
            before = sample()
            db.execute(text("""CREATE INDEX lab_pending ON payment_inbox(scope,created_at,id)
                               WHERE status IN ('pending','processing')"""))
            db.execute(text("ANALYZE payment_inbox"))
            after = sample()
            print("INBOX_PLAN",json.dumps(dict(before=before, after=after)))
            db.rollback()
