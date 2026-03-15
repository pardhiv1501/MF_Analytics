from contextlib import nullcontext
from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.funds.models import Fund, NAVRecord
from apps.pipeline.models import PipelineState
from django.utils import timezone

from apps.pipeline.tasks import backfill_all_funds, recover_stale_pipeline_states, run_incremental_sync


class DummyRateLimiter:
    def acquire(self) -> None:
        return None


@pytest.mark.django_db
def test_backfill_idempotent_after_crash(monkeypatch):
    fund_one = Fund.objects.create(
        scheme_code="FUND1",
        scheme_name="Fund One",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    fund_two = Fund.objects.create(
        scheme_code="FUND2",
        scheme_name="Fund Two",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )

    nav_payload = {
        date(2021, 1, 1): 100,
        date(2021, 1, 2): 101,
    }

    call_count = {"count": 0}

    def fake_fetch_nav_data(scheme_code, client, limiter):
        call_count["count"] += 1
        if scheme_code == fund_two.scheme_code and call_count["count"] == 2:
            raise RuntimeError("Simulated crash")
        return nav_payload

    monkeypatch.setattr("apps.pipeline.tasks.get_http_client", lambda: nullcontext())
    monkeypatch.setattr("apps.pipeline.tasks.fetch_nav_data", fake_fetch_nav_data)
    monkeypatch.setattr("apps.pipeline.tasks.MFAPIRateLimiter", DummyRateLimiter)

    with pytest.raises(RuntimeError):
        backfill_all_funds()

    backfill_all_funds()

    assert NAVRecord.objects.filter(fund=fund_one).count() == 2
    assert NAVRecord.objects.filter(fund=fund_two).count() == 2
    assert PipelineState.objects.get(fund=fund_one).backfill_complete is True
    assert PipelineState.objects.get(fund=fund_two).backfill_complete is True


@pytest.mark.django_db
def test_incremental_sync_advances_last_synced_date(monkeypatch):
    fund = Fund.objects.create(
        scheme_code="FUND3",
        scheme_name="Fund Three",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    PipelineState.objects.create(
        fund=fund,
        last_synced_date=date(2021, 1, 1),
        last_sync_status=PipelineState.STATUS_DONE,
    )

    nav_payload = {
        date(2021, 1, 1): 100,
        date(2021, 1, 2): 101,
        date(2021, 1, 3): 102,
    }

    monkeypatch.setattr("apps.pipeline.tasks.get_http_client", lambda: nullcontext())
    monkeypatch.setattr("apps.pipeline.tasks.fetch_nav_data", lambda *args, **kwargs: nav_payload)
    monkeypatch.setattr("apps.pipeline.tasks.MFAPIRateLimiter", DummyRateLimiter)

    job_id = run_incremental_sync()

    state = PipelineState.objects.get(fund=fund)
    assert state.last_synced_date == date(2021, 1, 3)
    assert Fund.objects.get(pk=fund.pk).latest_nav == Decimal("102")
    assert job_id is not None


@pytest.mark.django_db
def test_recover_stale_pipeline_states():
    fund = Fund.objects.create(
        scheme_code="FUND4",
        scheme_name="Fund Four",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    state = PipelineState.objects.create(
        fund=fund,
        last_sync_status=PipelineState.STATUS_RUNNING,
    )
    PipelineState.objects.filter(pk=state.pk).update(
        updated_at=timezone.now() - timedelta(days=1)
    )

    updated = recover_stale_pipeline_states()

    state.refresh_from_db()
    assert updated == 1
    assert state.last_sync_status == PipelineState.STATUS_PENDING
    assert state.error_message == "Recovered from stale running state."
