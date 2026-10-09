import hashlib,time
from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from app.models import RateBucket

def consume(db,identity,*,limit,seconds=60):
    now=int(time.time());window=now//seconds
    key=hashlib.sha256(identity.encode()).hexdigest()+':'+str(window)
    statement=insert(RateBucket).values(key=key,count=1,expires_at=(window+2)*seconds)
    count=db.execute(statement.on_conflict_do_update(index_elements=['key'],set_={'count':RateBucket.count+1}).returning(RateBucket.count)).scalar_one()
    if count>limit:raise HTTPException(429,'Request quota exceeded')
