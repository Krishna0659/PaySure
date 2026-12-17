"""Run as non-root with PostgreSQL binaries on PATH. Creates its own disposable cluster."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess as sp
import tempfile
import time

CLAIM = """WITH candidate AS (
 SELECT id FROM jobs WHERE status='pending' AND available_at<=now()
 ORDER BY available_at,id FOR UPDATE SKIP LOCKED LIMIT 1
), changed AS (
 UPDATE jobs SET status='done' FROM candidate c WHERE jobs.id=c.id RETURNING jobs.id
)
INSERT INTO postings SELECT id, sign, sign*125 FROM changed CROSS JOIN (VALUES(-1),(1)) AS legs(sign);"""
VERIFY = """SELECT count(*), count(*) filter(where status='done'),
 (select count(*) from postings),
 (select count(*) from (select id from postings group by id having count(*)<>2 or sum(amount)<>0) s),
 (select count(*) from postings join jobs using(id) where status<>'done' or id<=50000 or amount<>sign*125)
 FROM jobs"""
SEED = """CREATE TABLE jobs(id int primary key, status text, available_at timestamptz);
CREATE TABLE postings(id int references jobs, sign int check(sign in (-1,1)), amount bigint not null, primary key(id,sign));
INSERT INTO jobs SELECT i,case when i<=50000 then 'archived' else 'pending' end,
 '2020-01-01'::timestamptz FROM generate_series(1,51200) i;
ANALYZE jobs;"""


def run(root):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = str(s.getsockname()[1])
    env = {k:v for k,v in os.environ.items() if not k.startswith('PG')}
    env.update(PGHOST='127.0.0.1', PGPORT=port, PGUSER='lab', PGDATABASE='postgres',
               PGPASSWORD=secrets.token_hex(24), PGCONNECT_TIMEOUT='4')
    def call(*args):
        if args[0] in ('pg_ctl','initdb'):
            print(args[0],args[-1],flush=True)
            sp.run(args,cwd=root,env=env,check=True,timeout=480)
            return
        return sp.check_output(args, cwd=root, env=env, text=True, timeout=60).strip()
    def sql(query, db='postgres'):
        return call('psql','-XAtq','-v','ON_ERROR_STOP=1','-d',db,'-c',query)
    (root/'pw').write_text(env['PGPASSWORD']+'\n')
    call('initdb','-D','data','-U','lab','--pwfile=pw','-A','scram-sha-256',
         '--locale=C','-E','UTF8','-c','max_connections=32','-c','shared_buffers=64MB')
    call('pg_ctl','-D','data','-l','server.log','-o',f'-h 127.0.0.1 -p {port}','-w','start')
    try:
        print(sql('select version()'))
        from scheduler_lab import race
        race(env)
        sql(SEED)
        for label in ('baseline','partial'):
            if label=='partial':
                sql("CREATE INDEX ready ON jobs(available_at,id) WHERE status='pending'; ANALYZE jobs")
            print(label,sql('BEGIN; EXPLAIN (ANALYZE,BUFFERS) '+CLAIM+' ROLLBACK;'))
        (root/'claim.sql').write_text(CLAIM)
        for n in (1,2,4):
            sql("TRUNCATE postings; UPDATE jobs SET status='pending' WHERE id>50000")
            sql('VACUUM ANALYZE jobs')
            start=time.perf_counter()
            workers=[sp.Popen(['pgbench','-n','-c','1','-t',str(1200//n),'-f','claim.sql','-l',
                               '--log-prefix=timing'+str(n)+'_'],cwd=root,env=env,
                              stdout=sp.PIPE,stderr=sp.PIPE) for _ in range(n)]
            for w in workers:
                _,err=w.communicate(timeout=120)
                if w.returncode: raise RuntimeError(err)
            elapsed=time.perf_counter()-start
            times=sorted(int(line.split()[2]) for f in root.glob(f'timing{n}_*') for line in f.read_text().splitlines())
            check=sql(VERIFY)
            if check!='51200|1200|2400|0|0' or len(times)!=1200: raise RuntimeError(check)
            print(json.dumps(dict(processes=n,tps=round(1200/elapsed,2),
                 p50_p95_p99_us=[times[i-1] for i in (600,1140,1188)],check=check,
                 deadlocks_cumulative=int(sql("SELECT deadlocks FROM pg_stat_database WHERE datname=current_database()")))))
        call('pg_dump','-Fc','-f','dump','postgres')
        sql('CREATE TABLE after_backup(i int)')
        start=time.perf_counter()
        call('createdb','restored')
        call('pg_restore','-e','-d','restored','dump')
        if sql(VERIFY,'restored')!=check or sql("SELECT to_regclass('after_backup')",'restored'):
            raise RuntimeError('restore mismatch')
        print('restore_verified_seconds',round(time.perf_counter()-start,3),'post_dump_marker_absent')
    finally:
        call('pg_ctl','-D','data','-m','fast','-w','stop')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        run(Path(tmp))
