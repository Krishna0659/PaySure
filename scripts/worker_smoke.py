"""Exercise worker orchestration with process-local fakes, no DB or external network."""
from contextlib import nullcontext
import importlib.util
import multiprocessing as mp
from pathlib import Path
import sys
import threading
from unittest.mock import MagicMock, patch


def child(barrier, output):
    path = Path(__file__).resolve().parents[1] / "backend/app/commands/worker.py"
    spec = importlib.util.spec_from_file_location("isolated_worker", path)
    worker = importlib.util.module_from_spec(spec)
    dependencies = ("sqlalchemy", "app.core.config", "app.db.session",
                    "app.services.durable_work", "app.services.operations",
                    "app.services.payment_inbox", "app.services.provider_settlement")
    with patch.dict(sys.modules, {name: MagicMock() for name in dependencies}):
        spec.loader.exec_module(worker)
    worker.SessionLocal = lambda: nullcontext(object())
    history = []
    worker.report = lambda key, status: history.append(status)
    stop = threading.Event()
    def broken(db):
        history.append("injected")
        raise TimeoutError()
    def finish(db):
        history.append("finished")
        stop.set()
    worker.HANDLERS = {"jobs": broken, "email": finish,
                       "inbox": lambda db: history.append("overshoot")}
    _, roles = worker.configuration({"WORKER_ROLES": "jobs,email,inbox"})
    barrier.wait(timeout=30)
    worker.lane(stop, 0, roles)
    output.put(history)


if __name__ == "__main__":
    ctx = mp.get_context("spawn")
    for n in (1, 2, 4):
        barrier, output = ctx.Barrier(n), ctx.Queue()
        workers = [ctx.Process(target=child, args=(barrier,output)) for _ in range(n)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=45)
            if worker.exitcode != 0:
                raise RuntimeError("worker failed")
            if output.get(timeout=5) != ["running","injected","finished","stopped"]:
                raise RuntimeError("unexpected lane order")
        print(n, "processes: injected timeout isolated, next handler ran, stop respected")
