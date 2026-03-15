from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.analytics.tasks import compute_analytics_for_fund
from apps.funds.models import Fund
from apps.pipeline.models import PipelineState, SyncJob

from .ingestion import (
    fetch_nav_data,
    filter_nav_by_date,
    get_http_client,
    latest_nav_from_entries,
    upsert_nav_records,
)
from .rate_limiter import MFAPIRateLimiter


def _get_or_create_state(fund: Fund) -> PipelineState:
    state, _ = PipelineState.objects.get_or_create(fund=fund)
    return state


def _update_state(
    state: PipelineState,
    *,
    status: str,
    error_message: str | None = None,
    backfill_complete: bool | None = None,
    last_synced_date=None,
) -> None:
    state.last_sync_status = status
    state.error_message = error_message
    if backfill_complete is not None:
        state.backfill_complete = backfill_complete
    if last_synced_date is not None:
        state.last_synced_date = last_synced_date
    state.save(
        update_fields=[
            "last_sync_status",
            "error_message",
            "backfill_complete",
            "last_synced_date",
            "updated_at",
        ]
    )


@shared_task
def recover_stale_pipeline_states() -> int:
    cutoff = timezone.now() - timedelta(minutes=10)
    updated = PipelineState.objects.filter(
        last_sync_status=PipelineState.STATUS_RUNNING, updated_at__lt=cutoff
    ).update(
        last_sync_status=PipelineState.STATUS_PENDING,
        error_message="Recovered from stale running state.",
        updated_at=timezone.now(),
    )
    return updated


@shared_task
def backfill_all_funds() -> None:
    rate_limiter = MFAPIRateLimiter()
    recover_stale_pipeline_states()

    with get_http_client() as client:
        for fund in Fund.objects.all():
            state = _get_or_create_state(fund)
            if state.backfill_complete:
                continue
            _update_state(state, status=PipelineState.STATUS_RUNNING, error_message=None)
            try:
                nav_by_date = fetch_nav_data(fund.scheme_code, client, rate_limiter)
                with transaction.atomic():
                    upsert_nav_records(fund, nav_by_date)
                    latest = latest_nav_from_entries(nav_by_date)
                    if latest is not None:
                        latest_date, latest_nav = latest
                        Fund.objects.filter(pk=fund.pk).update(
                            latest_nav=latest_nav,
                            latest_nav_date=latest_date,
                        )
                        _update_state(
                            state,
                            status=PipelineState.STATUS_DONE,
                            error_message=None,
                            backfill_complete=True,
                            last_synced_date=latest_date,
                        )
                        fund_id = fund.pk
                        transaction.on_commit(lambda fund_id=fund_id: compute_analytics_for_fund.delay(fund_id))
                    else:
                        _update_state(
                            state,
                            status=PipelineState.STATUS_FAILED,
                            error_message="No NAV data returned from mfapi.",
                        )
                        raise ValueError(f"No NAV data for fund {fund.scheme_code}")
            except Exception as exc:
                _update_state(
                    state,
                    status=PipelineState.STATUS_FAILED,
                    error_message=str(exc),
                )
                raise


@shared_task
def run_incremental_sync(job_id: str | None = None) -> str:
    rate_limiter = MFAPIRateLimiter()
    recover_stale_pipeline_states()

    if job_id:
        job = SyncJob.objects.get(job_id=job_id)
        job.status = SyncJob.STATUS_RUNNING
        job.save(update_fields=["status"])
    else:
        job = SyncJob.objects.create(
            triggered_by=SyncJob.TRIGGER_SCHEDULED,
            status=SyncJob.STATUS_RUNNING,
        )

    try:
        with get_http_client() as client:
            for fund in Fund.objects.all():
                state = _get_or_create_state(fund)
                _update_state(state, status=PipelineState.STATUS_RUNNING, error_message=None)
                try:
                    nav_by_date = fetch_nav_data(fund.scheme_code, client, rate_limiter)
                    nav_by_date = filter_nav_by_date(nav_by_date, state.last_synced_date)
                    with transaction.atomic():
                        inserted_count, _ = upsert_nav_records(fund, nav_by_date)
                        latest = latest_nav_from_entries(nav_by_date)
                        if latest is not None:
                            latest_date, latest_nav = latest
                            Fund.objects.filter(pk=fund.pk).update(
                                latest_nav=latest_nav,
                                latest_nav_date=latest_date,
                            )
                            _update_state(
                                state,
                                status=PipelineState.STATUS_DONE,
                                error_message=None,
                                last_synced_date=latest_date,
                            )
                            fund_id = fund.pk
                            transaction.on_commit(
                                lambda fund_id=fund_id: compute_analytics_for_fund.delay(fund_id)
                            )
                        else:
                            _update_state(
                                state,
                                status=PipelineState.STATUS_DONE,
                                error_message=None,
                            )
                    job.funds_processed += 1
                    job.navs_inserted += inserted_count
                    job.save(update_fields=["funds_processed", "navs_inserted"])
                except Exception as exc:
                    _update_state(
                        state,
                        status=PipelineState.STATUS_FAILED,
                        error_message=str(exc),
                    )
                    raise
        job.status = SyncJob.STATUS_DONE
    except Exception:
        job.status = SyncJob.STATUS_FAILED
        raise
    finally:
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at"])

    return str(job.job_id)
