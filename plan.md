# Mutual Fund Analytics — Implementation Plan

## Tech Stack

- **Language**: Python 3.12+
- **Framework**: Django 5.x + Django REST Framework (class-based views)
- **Database**: MySQL 8.0+ (InnoDB engine)
- **Cache**: Redis (rate limiter state, analytics cache)
- **Task Queue**: Celery + Redis broker (single-threaded ingestion worker)
- **HTTP Client**: `httpx` (async-capable, for mfapi.in calls)

---

## Project Structure

```
mf_analytics/
├── manage.py
├── requirements.txt
├── DESIGN_DECISIONS.md
├── docker-compose.yml
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── local.py
│   │   └── production.py
│   ├── urls.py
│   └── celery.py
├── apps/
│   ├── funds/              # Fund metadata, NAV storage, API views
│   │   ├── models.py
│   │   ├── views.py
│   │   ├── serializers.py
│   │   ├── urls.py
│   │   └── filters.py
│   ├── pipeline/           # Ingestion, rate limiter, sync tasks
│   │   ├── models.py       # SyncJob, PipelineState
│   │   ├── views.py        # /sync/trigger, /sync/status
│   │   ├── rate_limiter.py
│   │   ├── ingestion.py
│   │   ├── tasks.py
│   │   └── urls.py
│   └── analytics/          # Pre-computation and query engine
│       ├── models.py       # FundAnalytics (pre-computed store)
│       ├── engine.py       # Computation logic
│       ├── tasks.py        # Celery tasks for pre-computation
│       └── views.py        # Exposed via /funds/{code}/analytics
└── tests/
    ├── test_rate_limiter.py
    ├── test_analytics.py
    ├── test_pipeline.py
    └── test_api.py
```

---

## Phase 1 — Database Schema

### `Fund`
| Field | Type | Notes |
|---|---|---|
| `scheme_code` | CharField PK | From mfapi.in, hardcoded at seed time |
| `scheme_name` | TextField | |
| `amc` | CharField | ICICI Prudential, HDFC, etc. |
| `category` | CharField | Equity: Mid Cap / Small Cap |
| `inception_date` | DateField | nullable |
| `latest_nav` | DecimalField(12,4) | Denormalized — updated on every sync |
| `latest_nav_date` | DateField | Denormalized — updated on every sync |
| `created_at` | DateTimeField | |
| `updated_at` | DateTimeField | |

> `latest_nav` and `latest_nav_date` are denormalized onto `Fund` to avoid N+1 queries on `GET /funds`. Updated atomically with each sync.

### `NAVRecord`
| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | |
| `fund` | FK → Fund | |
| `date` | DateField | |
| `nav` | DecimalField(12,4) | |

- **Unique constraint**: `(fund_id, date)` — enforced at DB level
- **Index**: `(fund_id, date DESC)` — primary query pattern
- No partitioning needed; 10 funds × ~5000 trading days ≈ 50,000 rows max

### `FundAnalytics`
| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | |
| `fund` | ForeignKey → Fund | NOT OneToOne — multiple windows per fund |
| `window` | CharField | `1Y`, `3Y`, `5Y`, `10Y` |
| `rolling_min` | FloatField | nullable |
| `rolling_max` | FloatField | nullable |
| `rolling_median` | FloatField | nullable — used for ranking |
| `rolling_p25` | FloatField | nullable |
| `rolling_p75` | FloatField | nullable |
| `max_drawdown` | FloatField | nullable — used for ranking |
| `cagr_min` | FloatField | nullable |
| `cagr_max` | FloatField | nullable |
| `cagr_median` | FloatField | nullable |
| `rolling_periods_analyzed` | IntegerField | 0 if insufficient history |
| `data_start` | DateField | nullable |
| `data_end` | DateField | nullable |
| `total_days` | IntegerField | nullable |
| `nav_data_points` | IntegerField | nullable |
| `status` | CharField | `ok` or `insufficient_history` |
| `computed_at` | DateTimeField | |

- **Unique constraint**: `(fund_id, window)` — exactly 4 rows per fund (1Y, 3Y, 5Y, 10Y)
- All metric fields are nullable; `status` field disambiguates missing data from computation errors

### `PipelineState`
| Field | Type | Notes |
|---|---|---|
| `fund` | OneToOneField | |
| `backfill_complete` | BooleanField | |
| `last_synced_date` | DateField | nullable |
| `last_sync_status` | CharField | `pending`, `running`, `done`, `failed` |
| `error_message` | TextField | nullable |
| `updated_at` | DateTimeField | |

### `SyncJob`
| Field | Type | Notes |
|---|---|---|
| `job_id` | UUIDField PK | |
| `triggered_by` | CharField | `manual`, `scheduled` |
| `status` | CharField | `queued`, `running`, `done`, `failed` |
| `started_at` | DateTimeField | |
| `finished_at` | DateTimeField | nullable |
| `funds_processed` | IntegerField | default 0 |
| `navs_inserted` | IntegerField | default 0 |

> `SyncJob` is the **sole source of truth** for job status. `django-celery-results` is NOT used — Celery tasks update `SyncJob` directly via model saves. This avoids dual sources of truth.

---

## Phase 2 — Rate Limiter (`pipeline/rate_limiter.py`)

### Design: Sliding Window Counters persisted in Redis

Three independent limiters enforced simultaneously before every outbound request:

```python
class MFAPIRateLimiter:
    LIMITS = [
        ("per_second", 2, 1),        # 2 req / 1s
        ("per_minute", 50, 60),      # 50 req / 60s
        ("per_hour", 300, 3600),     # 300 req / 3600s
    ]
```

**Algorithm — Sliding Window (Redis ZSET per window):**
1. For each limit window, store request timestamps in a Redis sorted set keyed by `mfapi:ratelimit:{window}`.
2. Before each request, execute a single Lua script that atomically:
   - Removes entries older than `now - window_seconds` from all three ZSETs
   - Counts remaining entries in each ZSET
   - If any count >= limit: returns the required wait time (oldest entry + window_seconds - now) for that window
   - Otherwise: inserts `now` into all three ZSETs and returns 0 (proceed)
3. The caller sleeps for `max(wait_times_across_all_windows)` if any window is full, then retries.

**Shared clock:** Use Redis `TIME` command (not `time.time()`) as the authoritative timestamp source. This eliminates multi-worker clock skew since all Celery workers read the same Redis clock.

**Worker isolation:** All rate-limited HTTP calls run in a **dedicated ingestion queue** (`queue=ingestion`) with a single Celery worker configured with `--concurrency=1`. This prevents multiple workers from competing through the limiter and eliminates blocking-sleep starvation of general-purpose workers.

```python
# celery.py
app.conf.task_routes = {
    "pipeline.tasks.fetch_nav": {"queue": "ingestion"},
}
# Start ingestion worker with:
# celery -A config worker -Q ingestion --concurrency=1
```

**Why sliding window over token bucket:**
- No boundary burst — a token bucket allows up to 2× burst at window edges
- Redis persistence means limiter state survives worker restarts
- ZSET entries provide a full audit log of request timestamps for compliance proof

**Proof of correctness:**
- Lua script is atomic in Redis (single-threaded execution) — no race conditions possible
- Single `--concurrency=1` ingestion worker means only one `acquire()` call is in-flight at a time
- Tests mock Redis `TIME` and assert computed wait durations — no real sleeping in unit tests

---

## Phase 3 — Data Pipeline (`pipeline/ingestion.py` + `tasks.py`)

### Tracked Schemes (hardcoded scheme codes)

Scheme codes are looked up **once manually** on mfapi.in and hardcoded below. They are loaded via `python manage.py seed_funds` — NOT at application startup — to avoid boot-time external API dependency.

```python
TRACKED_SCHEMES = [
    {"scheme_code": "120503", "amc": "ICICI Prudential", "category": "Equity: Mid Cap Direct Growth",   "scheme_name": "ICICI Prudential Midcap Fund - Direct Plan - Growth"},
    {"scheme_code": "125354", "amc": "ICICI Prudential", "category": "Equity: Small Cap Direct Growth", "scheme_name": "ICICI Prudential Smallcap Fund - Direct Plan - Growth"},
    {"scheme_code": "119598", "amc": "HDFC",             "category": "Equity: Mid Cap Direct Growth",   "scheme_name": "HDFC Mid-Cap Opportunities Fund - Direct Plan - Growth"},
    {"scheme_code": "118989", "amc": "HDFC",             "category": "Equity: Small Cap Direct Growth", "scheme_name": "HDFC Small Cap Fund - Direct Plan - Growth"},
    {"scheme_code": "120465", "amc": "Axis",             "category": "Equity: Mid Cap Direct Growth",   "scheme_name": "Axis Midcap Fund - Direct Plan - Growth"},
    {"scheme_code": "125494", "amc": "Axis",             "category": "Equity: Small Cap Direct Growth", "scheme_name": "Axis Small Cap Fund - Direct Plan - Growth"},
    {"scheme_code": "125497", "amc": "SBI",              "category": "Equity: Mid Cap Direct Growth",   "scheme_name": "SBI Magnum Midcap Fund - Direct Plan - Growth"},
    {"scheme_code": "125350", "amc": "SBI",              "category": "Equity: Small Cap Direct Growth", "scheme_name": "SBI Small Cap Fund - Direct Plan - Growth"},
    {"scheme_code": "118778", "amc": "Kotak Mahindra",   "category": "Equity: Mid Cap Direct Growth",   "scheme_name": "Kotak Emerging Equity Fund - Direct Plan - Growth"},
    {"scheme_code": "120716", "amc": "Kotak Mahindra",   "category": "Equity: Small Cap Direct Growth", "scheme_name": "Kotak Small Cap Fund - Direct Plan - Growth"},
]
```

> Verify these codes against mfapi.in before running `seed_funds`. Update any that have changed.

### Backfill Flow (Celery task: `backfill_all_funds`)
```
for each fund with backfill_complete=False:
    1. acquire() from rate limiter
    2. GET https://api.mfapi.in/mf/{scheme_code}
    3. Parse full nav[] array from response
    4. Bulk upsert into NAVRecord:
       INSERT INTO nav_record (fund_id, date, nav) VALUES (...)
       ON DUPLICATE KEY UPDATE nav = VALUES(nav)
    5. Update Fund.latest_nav and Fund.latest_nav_date from most recent entry
    6. Mark PipelineState.backfill_complete = True, last_synced_date = today
    7. Enqueue compute_analytics_for_fund(fund_id)
```

- `ON DUPLICATE KEY UPDATE` ensures NAV corrections are captured (not silently ignored)
- Operation is fully idempotent — crash at any step is safe to retry
- 10 funds = 10 requests total for full backfill, well within all rate limits

### Incremental Sync (Celery beat: daily at 11 PM IST)
```
for each fund:
    1. acquire() from rate limiter
    2. GET https://api.mfapi.in/mf/{scheme_code}  ← full history fetch (mfapi has no date filter)
    3. Filter nav[] entries where date >= last_synced_date (>= not > to catch same-day corrections)
    4. Bulk upsert filtered records:
       INSERT INTO nav_record ... ON DUPLICATE KEY UPDATE nav = VALUES(nav)
    5. Update Fund.latest_nav, Fund.latest_nav_date
    6. Update PipelineState.last_synced_date = today
    7. Trigger compute_analytics_for_fund(fund_id)
```

> mfapi.in has no `?from_date=` parameter, so a full history fetch per fund is unavoidable. At 10 funds/day this is 10 requests — negligible. The in-memory filter on `date >= last_synced_date` keeps DB writes minimal.

### Resumability
- `PipelineState` tracks per-fund progress
- A recovery task runs on worker startup: finds any `PipelineState` with `last_sync_status = "running"` and `updated_at` older than 10 minutes, resets to `pending`, and re-queues
- `SyncJob` records aggregate progress; Celery tasks call `SyncJob.save()` to update status directly

---

## Phase 4 — Analytics Engine (`analytics/engine.py`)

### Input
All `NAVRecord` entries for a fund, sorted ascending by date, loaded into a pandas DataFrame.

### NAV Gap Handling
- Weekend/holiday gaps: forward-fill NAV values for rolling window calculations (standard practice — mutual fund NAV does not change on non-trading days)
- If a fund has fewer trading days than the window requires, set `FundAnalytics.status = "insufficient_history"` and leave all metric fields as `null`. Never return silent zeroes.

### Rolling Returns (for window W years)
```python
window_days = W * 365
rolling_returns = []

for i, row in enumerate(nav_series):
    target_date = row.date + timedelta(days=window_days)
    future_nav = nav_series.asof(target_date)   # forward-fill lookup
    if future_nav is None:
        continue
    cagr = (future_nav / row.nav) ** (1 / W) - 1
    rolling_returns.append(cagr * 100)

stats = {
    "min": np.min(rolling_returns),
    "max": np.max(rolling_returns),
    "median": np.median(rolling_returns),
    "p25": np.percentile(rolling_returns, 25),
    "p75": np.percentile(rolling_returns, 75),
}
```

### Max Drawdown
```python
peak = nav_series[0]
max_dd = 0.0
for nav in nav_series:
    peak = max(peak, nav)
    drawdown = (nav - peak) / peak
    max_dd = min(max_dd, drawdown)
# max_dd is negative, e.g. -0.321 → stored as -32.1
```

### CAGR Distribution
- Derived from the same `rolling_returns` list — min/max/median extracted directly.

### Pre-computation Trigger
- After each backfill or incremental sync, Celery task `compute_analytics_for_fund(fund_id)` computes all 4 windows and does:
  ```sql
  INSERT INTO fund_analytics (fund_id, window, ...) VALUES (...)
  ON DUPLICATE KEY UPDATE rolling_median = VALUES(rolling_median), ...
  ```
- Pre-computed results serve all API queries with <200ms response time guaranteed.

---

## Phase 5 — HTTP API

All views are Django REST Framework `APIView` or `ListAPIView` subclasses. No raw SQL — Django ORM only, MySQL-compatible.

### `GET /funds`
- Class: `FundListView(ListAPIView)`
- Serializer: `FundSerializer` — includes `latest_nav` and `latest_nav_date` from denormalized fields (no subquery, no N+1)
- Filtering: `django-filter` with `category`, `amc` query params

### `GET /funds/{code}`
- Class: `FundDetailView(RetrieveAPIView)`
- Returns: fund metadata + `latest_nav` from the `Fund` model's denormalized fields

### `GET /funds/{code}/analytics`
- Class: `FundAnalyticsView(APIView)`
- Query param: `window` (required, validated against `["1Y","3Y","5Y","10Y"]`)
- Always returns **HTTP 200** for a valid `scheme_code`
- If `FundAnalytics` row exists with `status = "ok"`: return full analytics payload
- If row exists with `status = "insufficient_history"`: return `{ "status": "insufficient_history", "window": "...", "fund_code": "..." }`
- If row does not exist yet (sync pending): return `{ "status": "pending" }`
- HTTP 404 only for unknown `scheme_code`

### `GET /funds/rank`
- Class: `FundRankView(APIView)`
- Query params: `category` (required), `sort_by` (`median_return` | `max_drawdown`, default `median_return`), `window` (required), `limit` (default 5)
- Sorting field mapping:
  - `median_return` → `FundAnalytics.rolling_median` (descending)
  - `max_drawdown` → `FundAnalytics.max_drawdown` (descending, least negative = best)
- Filters: `FundAnalytics.status = "ok"` only — excludes insufficient-history funds from ranking
- All data from pre-computed table — pure indexed lookup

### `POST /sync/trigger`
- Class: `SyncTriggerView(APIView)`
- Creates a `SyncJob` record, enqueues Celery task `run_incremental_sync(job_id)`
- Returns `{ "job_id": "...", "status": "queued" }`

### `GET /sync/status`
- Class: `SyncStatusView(APIView)`
- Returns latest `SyncJob` + all `PipelineState` rows

---

## Phase 6 — Tests

### `test_rate_limiter.py`
- **Unit tests (mocked clock)**: mock Redis `TIME` command; assert computed wait duration is correct when per-second, per-minute, and per-hour windows are full — no real sleeping
- **Concurrency test**: run 10 threads all calling `acquire()` simultaneously; assert total requests issued never exceeds limits using a mock clock advancing in fixed increments
- **State persistence test**: populate Redis ZSET with timestamps, simulate worker restart (new limiter instance pointed at same Redis), assert state is correctly read and limits still respected
- **All three limits simultaneously**: craft a scenario where per-second is fine but per-minute is full; assert the per-minute wait is returned

### `test_analytics.py`
- Load a manually crafted NAV fixture (known values), compute expected CAGR by hand, assert engine output matches to 2 decimal places
- Verify max drawdown on a step-down series with a known correct answer (e.g. 100 → 80 → 60 → max drawdown = -40%)
- Verify `p25`/`p75` against `numpy.percentile` reference values
- Fund with 2Y of NAV data → assert 3Y/5Y/10Y windows produce `status = "insufficient_history"` with null metrics
- Fund with exactly W years of data → assert boundary is handled (at least 1 rolling period analyzed)

### `test_pipeline.py`
- Simulate crash mid-backfill (mock raises exception after inserting 5 records); re-run; assert no duplicate NAV records and all records are eventually present (`ON DUPLICATE KEY UPDATE` idempotency)
- Assert `PipelineState.last_synced_date` advances correctly after incremental sync
- Assert stale `running` states older than 10 minutes are re-queued by recovery task
- Assert `Fund.latest_nav` is updated after sync

### `test_api.py`
- `GET /funds/rank` returns HTTP 400 if `window` or `category` is missing
- `GET /funds/{code}/analytics` returns HTTP 200 with `"status": "insufficient_history"` (not 404) for a valid fund with insufficient data
- `GET /funds/{code}/analytics` returns HTTP 404 only for an unknown `scheme_code`
- `GET /funds/rank` excludes funds with `status = "insufficient_history"`
- Response time assertion: pre-load analytics fixtures, assert endpoint responds in <200ms using `time.time()` delta

---

## Phase 7 — DESIGN_DECISIONS.md

Cover these sections (2–3 pages):

1. **Rate Limiting Strategy** — sliding window with Redis ZSET, Lua atomicity, Redis TIME as shared clock, proof of correctness
2. **Three Concurrent Limits Coordination** — single Lua script checks all three windows atomically; max-wait computed across all three before every request
3. **Single-threaded Ingestion Worker** — why `--concurrency=1` on the ingestion queue eliminates worker starvation and simplifies the correctness proof
4. **Backfill Orchestration** — mfapi returns full history in one call; 10 requests covers full backfill; `ON DUPLICATE KEY UPDATE` enables idempotent crash recovery
5. **Storage Schema** — NAVRecord with `(fund_id, date)` unique constraint; FundAnalytics as pre-computed cache with `(fund_id, window)` unique constraint; `latest_nav` denormalized on Fund for O(1) list queries
6. **Pre-computation vs On-demand** — all analytics pre-computed at ingest time; API is a pure indexed read; justification for <200ms SLA
7. **Insufficient History Handling** — windows with insufficient data produce a `FundAnalytics` row with `status = "insufficient_history"` and null metrics; API always returns HTTP 200 for valid fund codes; no silent zeroes; excluded from ranking
8. **Extensibility** — raw `NAVRecord` table with `(fund_id, date)` index enables arbitrary date-range slicing; e.g. post-COVID analysis (`date >= 2020-04-01`), event-based return windows, YTD performance — all achievable by filtering the same table with no schema changes

---

## Execution Order for Cursor

1. Set up Django project scaffold + `docker-compose.yml` (MySQL + Redis + Celery with separate ingestion queue)
2. Define all models + migrations (Fund with denormalized nav fields, NAVRecord, FundAnalytics as ForeignKey with UniqueConstraint, PipelineState, SyncJob)
3. Create `python manage.py seed_funds` management command using hardcoded `TRACKED_SCHEMES`
4. Implement `rate_limiter.py` (Redis ZSET sliding window, Lua script, Redis TIME clock) + its tests
5. Implement `ingestion.py` (backfill + incremental, MySQL `ON DUPLICATE KEY UPDATE`) + Celery task routing to ingestion queue
6. Run `seed_funds`, then trigger backfill, verify NAV data in DB
7. Implement `analytics/engine.py` (pandas, numpy) + its tests
8. Wire Celery task to trigger analytics recompute after sync; verify `FundAnalytics` rows are populated
9. Implement all API views + serializers + URL routing
10. Write API tests + pipeline resumability tests
11. Write `DESIGN_DECISIONS.md`

---

## Key Dependencies (`requirements.txt`)

```
django>=5.0
djangorestframework
django-filter
celery[redis]
redis
httpx
pandas
numpy
mysqlclient
django-celery-beat       # for scheduled incremental sync (Celery beat)
pytest-django
factory-boy
```