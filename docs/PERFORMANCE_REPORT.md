# Sandbox performance and reproducibility

## HTTP results

[Run 50021024526](evidence/recovery-and-load.txt), Ubuntu 24.04 GitHub-hosted runner, PostgreSQL 18.4, Python 3.13.11, one loopback Uvicorn server, k6 1.0.0, four virtual users. The application fixture signs synthetic identities, simulates provider responses and raises test-only request quotas. Each scenario starts with a separate migrated database. No external HTTP payment traffic.

| Scenario | Iterations | Iterations/s | HTTP p50 / p95 / p99 ms | API CPU % | API RSS KiB |
|---|---:|---:|---|---:|---:|
| Invoice creation | 200 | 68.89 | 54.27 / 72.79 / 126.99 | 84.2 | 120036 |
| Invalid total rejected | 200 | 172.50 | 20.62 / 34.04 / 39.17 | 72.8 | 119140 |
| Submit, approve, release | 40 | 21.17 | 50.63 / 101.09 / 147.43 | 78.2 | 121464 |
| Duplicate callbacks and competing approvals | 40 | 20.34 | 58.86 / 96.02 / 138.37 | 79.4 | 122248 |

Only the creation and release rows measure successful business completions. Release HTTP command p50/p95/p99 was 74.80/145.54/158.47 ms. The conflict case required two accepted duplicate callbacks returning one inbox identity, one approval and one rejection. Every run checked committed counts and accounting alarms. Zero unexpected responses. HTTP quantiles include setup and verification requests. CPU is the largest sampled process-lifetime average from ps, RSS is maximum sampled resident size. Polling every 200 ms can miss short spikes.

[Prior trial 50020689790](evidence/transaction-lab.txt) recorded 82.45 creations/s and 26.71 allocations/s. These short samples vary with the runner. No sustained or production capacity claim.

## Real worker processes

Each case created 200 notification escalation jobs with synthetic missing notification IDs. Every job finished on its first claim. The trigger measured enqueue-to-claim latency including time preparing the batch. Workers had already started. No external messages were sent.

| Processes | First drain s | Repeat drain s | Repeat p95 claim ms |
|---:|---:|---:|---:|
|1|1.649|1.750|1675.166|
|2|1.345|1.701|1642.809|
|4|1.248|1.808|1731.945|

Both samples recorded zero deadlocks and zero observed lock wait milliseconds in pg_locks samples about 50 ms apart. Short waits could be missed. Idle polling can dominate these small batches. Four processes did not consistently improve drain time. Keep the default until a longer representative workload demonstrates a benefit.

## Migrated inbox query

The test seeds 50,000 completed rows and 1,000 pending rows, verifies the same first event, and measures EXPLAIN ANALYZE with buffers on both sides of migration d6e7f8a9b0c1. One warm-up and seven measured selections per plan. The repeat median fell from 8.590 to 0.020 ms. Median shared buffer hits fell from 1,458 to 4. The first CI comparison was 4.564 to 0.019 ms. Equal timestamps now break ties by ID. The index includes pending and processing so expired leases remain discoverable. A standard CREATE INDEX takes a write-blocking lock during construction. Use a maintenance window for populated environments.

## Reproduce

Use the transaction-lab and backend jobs in .github/workflows/ci.yml with no external secrets. For local HTTP runs install the frozen backend with all extras, provision a disposable loopback PostgreSQL role with CREATEDB and set TEST_DATABASE_URL to its paysure_test database. Run `bash scripts/load-lab.sh` on Linux with k6, curl and ps. Run `pytest -s tests/test_query_lab.py tests/test_staging_workers.py tests/test_allocation_races.py tests/test_worker_scaling.py` inside the backend virtual environment. Failure injection is tested separately from throughput. A failed invariant invalidates the run.

## Synthetic PostgreSQL microbenchmark

Windows, PostgreSQL 16.11, Python 3.11, single machine. The first successful microbenchmark trial used a manually initialized loopback cluster with SCRAM authentication. The scheduler experiment ran separately against that cluster. The combined script automates setup. Earlier automatic initialization attempts timed out or were interrupted, including a 280-second timeout and Windows temporary-directory cleanup failure. No application migrations or external traffic were involved.

Run `python scripts/queue_lab.py` from a private writable directory containing the checkout with PostgreSQL tools on PATH. Requires an unprivileged OS user. The script creates a disposable cluster with random credentials. Run `python scripts/worker_smoke.py` separately. See [plans and results](evidence/queue-lab.txt).

The simplified table starts with 50,000 archived and 1,200 eligible rows. Each process runs one pgbench client. Each transaction claims a pending row with SKIP LOCKED, marks it done and inserts opposite signed 125-paise legs in one statement. Wall throughput includes process startup. Latencies come from the pgbench log, nearest rank.

| Processes | Claims/s | p50 ms | p95 ms | p99 ms | Cumulative deadlocks |
|---:|---:|---:|---:|---:|---:|
|1|305.87|2.281|4.384|6.133|0|
|2|449.23|2.454|4.675|6.120|0|
|4|492.18|2.980|6.962|11.902|0|

Each run verified 51,200 rows, 1,200 completed claims, 2,400 postings, zero invalid groups and zero wrong legs. A rolled-back EXPLAIN ANALYZE measured 33.886 ms before and 10.691 ms after a pending-only index on available_at,id. One ordered observation per plan is sensitive to cache state. The migrated application query was measured separately before adopting its own index.

## Fresh-cluster repeat

The [combined harness](evidence/combined-lab.txt) completed successfully including initialization, elections, restore and clean shutdown. Use the bundled script with PostgreSQL 16.11 on PATH. Run from the checkout root, outside any synchronized or shared folder. Windows setup may take several minutes.

| Processes | Claims/s | p50 ms | p95 ms | p99 ms | Cumulative deadlocks |
|---:|---:|---:|---:|---:|---:|
|1|349.24|2.263|2.773|3.529|0|
|2|496.37|2.460|3.428|5.008|0|
|4|506.43|3.063|7.357|12.181|0|

The rolled-back plan took 30.962 ms before and 7.748 ms after indexing. Every count and balance check passed. Going from two processes to four added about 2% throughput while p99 more than doubled. Start the next application experiment at two processes and keep one and four as controls. Neither trial supports choosing a production worker count.
