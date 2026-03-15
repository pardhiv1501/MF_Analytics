from __future__ import annotations

from celery import shared_task

from apps.analytics.engine import compute_fund_analytics
from apps.analytics.models import FundAnalytics
from apps.funds.models import Fund


@shared_task
def compute_analytics_for_fund(fund_id: str) -> int:
    results = compute_fund_analytics(fund_id)
    for window, result in results.items():
        FundAnalytics.objects.update_or_create(
            fund_id=fund_id,
            window=window,
            defaults={
                "rolling_min": result.rolling_min,
                "rolling_max": result.rolling_max,
                "rolling_median": result.rolling_median,
                "rolling_p25": result.rolling_p25,
                "rolling_p75": result.rolling_p75,
                "max_drawdown": result.max_drawdown,
                "cagr_min": result.cagr_min,
                "cagr_max": result.cagr_max,
                "cagr_median": result.cagr_median,
                "rolling_periods_analyzed": result.rolling_periods_analyzed,
                "data_start": result.data_start,
                "data_end": result.data_end,
                "total_days": result.total_days,
                "nav_data_points": result.nav_data_points,
                "status": result.status,
            },
        )
    return len(results)


@shared_task
def compute_analytics_for_all_funds() -> int:
    total = 0
    for fund in Fund.objects.all():
        total += compute_analytics_for_fund(fund.scheme_code)
    return total
