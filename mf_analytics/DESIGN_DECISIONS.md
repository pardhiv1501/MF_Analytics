# Design Decisions — Mutual Fund Analytics

## 1. Rate Limiting Strategy
Outbound calls to `mfapi.in` must satisfy three strict limits (per-second, per-minute, per-hour). The service uses a Redis ZSET sliding-window algorithm implemented as a Lua script, so cleanup, counting, and insertion are atomic. Each request records a timestamp, and the script computes the maximum wait across windows before allowing the call. Redis persistence ensures rate-limit state survives worker restarts and preserves a full audit trail of request timestamps.

## 2. Three Concurrent Limits Coordination
All three limits are enforced inside a single Redis Lua script call. The script checks each window, computes the required wait time if a window is full, and inserts the timestamp only if all windows are under their limits. The caller sleeps for the maximum required wait and retries. This avoids independent limiters drifting out of sync and ensures provable compliance.

## 3. Single-Threaded Ingestion Worker
Rate-limited tasks run on a dedicated ingestion queue with `--concurrency=1`. This isolates any required waits from other workloads and removes the risk of rate-limiter contention across workers. The result is a simpler correctness model and zero starvation for unrelated Celery workers.

## 4. Backfill Orchestration
`mfapi.in` returns full history in one call per scheme, so the initial backfill is a small, bounded number of requests. The ingestion flow is idempotent: NAV records are inserted in bulk with conflict-safe operations, and `PipelineState` is updated per fund. If a task crashes mid-run, rerunning backfill does not duplicate data.

## 5. Storage Schema
`NAVRecord` uses a unique constraint on `(fund_id, date)` and an index on `(fund_id, date DESC)` to match the primary query patterns. `FundAnalytics` stores four rows per fund (1Y/3Y/5Y/10Y) with a unique `(fund_id, window)` constraint. `Fund.latest_nav` and `Fund.latest_nav_date` are denormalized to avoid N+1 queries on fund listings.

## 6. Pre-computation vs On-demand
All analytics are pre-computed immediately after backfill or incremental sync. API reads are pure indexed lookups from `FundAnalytics`, enabling fast (<200ms) responses without runtime heavy computation. This keeps API latency predictable and eliminates expensive, repeated per-request calculations.

## 7. Insufficient History Handling
If a fund does not have enough history for a window, a `FundAnalytics` row is still created with `status = "insufficient_history"` and null metrics. The `/funds/{code}/analytics` endpoint always returns HTTP 200 for valid fund codes and returns a clear status instead of silent zeros. Ranking excludes insufficient-history rows entirely.

## 8. Extensibility for Ad-hoc Queries
The raw `NAVRecord` table supports arbitrary date-range analysis (e.g., post-COVID performance from `2020-04-01`). Adding new analytics windows or custom periods requires no schema changes; all computations can be derived from the same indexed NAV series.
