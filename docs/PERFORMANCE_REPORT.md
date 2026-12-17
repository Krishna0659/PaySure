# Isolated measurements

Windows, PostgreSQL 16.11, Python 3.11, single machine. The first successful trial used a manually initialized loopback cluster with SCRAM authentication. The scheduler experiment ran separately against that cluster. The combined script automates setup. Earlier automatic initialization attempts timed out or were interrupted, including a 280-second timeout and Windows temporary-directory cleanup failure. No application migrations or external traffic were involved.

Run `python scripts/queue_lab.py` from a private writable directory containing the checkout with PostgreSQL tools on PATH. Requires an unprivileged OS user. The script creates a disposable cluster with random credentials. Run `python scripts/worker_smoke.py` separately. See [plans and results](evidence/queue-lab.txt).

The simplified table starts with 50,000 archived and 1,200 eligible rows. Each process runs one pgbench client. Each transaction claims a pending row with SKIP LOCKED, marks it done and inserts opposite signed 125-paise legs in one statement. Wall throughput includes process startup. Latencies come from the pgbench log, nearest rank.

| Processes | Claims/s | p50 ms | p95 ms | p99 ms | Cumulative deadlocks |
|---:|---:|---:|---:|---:|---:|
|1|305.87|2.281|4.384|6.133|0|
|2|449.23|2.454|4.675|6.120|0|
|4|492.18|2.980|6.962|11.902|0|

Each run verified 51,200 rows, 1,200 completed claims, 2,400 postings, zero invalid groups and zero wrong legs. A rolled-back EXPLAIN ANALYZE measured 33.886 ms before and 10.691 ms after a pending-only index on available_at,id. One ordered observation per plan is sensitive to cache state. The production claim includes retry leases and different predicates. No schema change or application speedup is justified by these results alone.

## Fresh-cluster repeat

The [combined harness](evidence/combined-lab.txt) completed successfully including initialization, elections, restore and clean shutdown. Use the bundled script with PostgreSQL 16.11 on PATH. Run from the checkout root, outside any synchronized or shared folder. Windows setup may take several minutes.

| Processes | Claims/s | p50 ms | p95 ms | p99 ms | Cumulative deadlocks |
|---:|---:|---:|---:|---:|---:|
|1|349.24|2.263|2.773|3.529|0|
|2|496.37|2.460|3.428|5.008|0|
|4|506.43|3.063|7.357|12.181|0|

The rolled-back plan took 30.962 ms before and 7.748 ms after indexing. Every count and balance check passed. Going from two processes to four added about 2% throughput while p99 more than doubled. Start the next application experiment at two processes and keep one and four as controls. Neither trial supports choosing a production worker count.

## Application runs still required

In a disposable test environment start `python -m tests.browser_server` from backend. From the repository root run `k6 run scripts/invoices.k6.js`. Restart the fixture with a fresh database and run `k6 run -e CASE=reject scripts/invoices.k6.js`. Require clean exit, zero unexpected responses and exact final row counts. These are invoice scenarios only. The controlled allocation, callback and dispatch races are pytest cases. They are not load measurements.

No measured business TPS, API latency, financial command latency, lock wait distribution, production queue delay, CPU, memory or application error rates. No sustained scaling claim. Repeat on migrated data with all workload classes, sampling pg_stat_activity, blocking PIDs, deadlock deltas, process CPU and resident memory. Reject any unbalanced run regardless of speed.
