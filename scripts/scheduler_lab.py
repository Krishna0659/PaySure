"""Exercise the actual worker CLAIM SQL via independent psql processes."""
import ast
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier



def race(env):
    # Only a fresh, disposable database created by queue_lab may call this.
    tree = ast.parse((Path(__file__).resolve().parents[1] / 'backend/app/commands/worker.py').read_text())
    constants = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n, ast.Assign) and n.targets[0].id in ('CLAIM', 'LOCK')}
    lock = constants['LOCK']
    def sql(query):
        return subprocess.check_output(['psql','-XAtq','-v','ON_ERROR_STOP=1','-c',query],
                                       env=env,text=True,timeout=20).strip()
    sql('CREATE TABLE worker_heartbeats(key varchar(100) primary key, seen_at timestamptz, status varchar(30))')
    for n in (1,2,4):
        sql("UPDATE worker_heartbeats SET seen_at=now()-interval '6 minutes'")
        barrier = Barrier(n)
        def claim(_):
            barrier.wait(timeout=10)
            script = (f"SELECT pg_try_advisory_lock({lock}) AS won \\gset\n"
                      "\\if :won\n" + constants['CLAIM'] + ";\nSELECT pg_sleep(0.1);\n\\endif\n")
            return subprocess.check_output(['psql','-XAtq','-v','ON_ERROR_STOP=1'],
                                           input=script,env=env,text=True,timeout=20).strip()
        with ThreadPoolExecutor(n) as pool:
            wins = list(pool.map(claim, range(n))).count("scheduler:reconciliation")
        if wins != 1 or sql(constants['CLAIM']):
            raise RuntimeError('scheduler duplicate or missed election')
        print('scheduler_processes', n, 'wins', wins, 'immediate_repeat_blocked')
