# Mutual Fund Analytics

## Prerequisites

### Option 1 — Full Docker (recommended)
- Docker Desktop

### Option 2 — Manual (local development)
- Python 3.12+
- Docker Desktop (for MySQL + Redis)
- Git

## .env setup
Copy the example env file from `mf_analytics/`:

```powershell
cd mf_analytics
Copy-Item .env.example .env
```

## Option 1 — Full Docker (recommended)
From `mf_analytics/`:
```bash
docker compose up
```
Everything (Django, Celery worker, Celery beat, MySQL, Redis) starts automatically.

## Option 2 — Manual (local development)
From the repo root:

**Terminal 1 (services)**
```bash
cd mf_analytics
docker compose up -d
```

**Terminal 2 (Django)**
```bash
cd mf_analytics
Get-Content .env | ForEach-Object { if ($_ -match '^(.*?)=(.*)$') { Set-Item -Path \"env:$($matches[1])\" -Value $matches[2] } }
py manage.py migrate
py manage.py seed_funds
py manage.py runserver 127.0.0.1:8000
```

**Terminal 3 (Celery worker)**
```bash
cd mf_analytics
celery -A config worker -Q ingestion --concurrency=1 --loglevel=info
```

**Terminal 4 (Celery beat)**
```bash
cd mf_analytics
celery -A config beat --loglevel=info
```

**Trigger backfill**
```bash
curl -X POST http://localhost:8000/sync/trigger/
```

## Run the test suite
From the repo root (`MF_Analytics/`):
```bash
py -m pytest
```

## API endpoints
Base URL: `http://127.0.0.1:8000`

### GET /funds
```bash
curl "http://127.0.0.1:8000/funds/?category=Equity:%20Mid%20Cap%20Direct%20Growth&amc=Kotak%20Mahindra"
```
Response shape:
```json
{
  "count": 10,
  "next": null,
  "previous": null,
  "results": [
    {
      "scheme_code": "118778",
      "scheme_name": "Kotak Emerging Equity Fund - Direct Plan - Growth",
      "amc": "Kotak Mahindra",
      "category": "Equity: Mid Cap Direct Growth",
      "inception_date": null,
      "latest_nav": null,
      "latest_nav_date": null
    }
  ]
}
```

### GET /funds/{code}
```bash
curl "http://127.0.0.1:8000/funds/118778/"
```
Response shape:
```json
{
  "scheme_code": "118778",
  "scheme_name": "Kotak Emerging Equity Fund - Direct Plan - Growth",
  "amc": "Kotak Mahindra",
  "category": "Equity: Mid Cap Direct Growth",
  "inception_date": null,
  "latest_nav": null,
  "latest_nav_date": null
}
```

### GET /funds/{code}/analytics?window=1Y
```bash
curl "http://127.0.0.1:8000/funds/118778/analytics/?window=1Y"
```
Response shape (status = ok):
```json
{
  "window": "1Y",
  "status": "ok",
  "rolling_min": -12.34,
  "rolling_max": 45.67,
  "rolling_median": 10.12,
  "rolling_p25": 3.45,
  "rolling_p75": 20.89,
  "max_drawdown": -32.1,
  "cagr_min": -12.34,
  "cagr_max": 45.67,
  "cagr_median": 10.12,
  "rolling_periods_analyzed": 3001,
  "data_start": "2013-01-02",
  "data_end": "2026-03-13",
  "total_days": 4818,
  "nav_data_points": 3246,
  "computed_at": "2026-03-15T17:02:49.515998+05:30",
  "fund_code": "118778"
}
```
Response shape (status = insufficient_history or pending):
```json
{
  "status": "insufficient_history",
  "fund_code": "118778",
  "window": "1Y"
}
```
```json
{
  "status": "pending",
  "fund_code": "118778",
  "window": "1Y"
}
```

### GET /funds/rank
```bash
curl "http://127.0.0.1:8000/funds/rank/?category=Equity:%20Mid%20Cap%20Direct%20Growth&window=1Y&sort_by=median_return&limit=5"
```
Response shape:
```json
{
  "count": 5,
  "results": [
    {
      "scheme_code": "118778",
      "scheme_name": "Kotak Emerging Equity Fund - Direct Plan - Growth",
      "amc": "Kotak Mahindra",
      "category": "Equity: Mid Cap Direct Growth",
      "window": "1Y",
      "rolling_median": 22.13,
      "max_drawdown": -48.58
    }
  ]
}
```

### POST /sync/trigger
```bash
curl -X POST "http://127.0.0.1:8000/sync/trigger/"
```
Response shape:
```json
{
  "job_id": "c2b5a8fc-41ae-4ff8-9dd5-0d8fda6951c1",
  "status": "queued"
}
```

### GET /sync/status
```bash
curl "http://127.0.0.1:8000/sync/status/"
```
Response shape:
```json
{
  "latest_job": {
    "job_id": "c2b5a8fc-41ae-4ff8-9dd5-0d8fda6951c1",
    "triggered_by": "manual",
    "status": "done",
    "started_at": "2026-03-15T17:02:46.610317+05:30",
    "finished_at": "2026-03-15T17:02:58.402901+05:30",
    "funds_processed": 10,
    "navs_inserted": 31634
  },
  "pipeline_states": [
    {
      "fund_code": "118778",
      "backfill_complete": true,
      "last_synced_date": "2026-03-13",
      "last_sync_status": "done",
      "error_message": null,
      "updated_at": "2026-03-15T17:02:50.015998+05:30"
    }
  ]
}
```
