from datetime import date, timedelta

import pytest

from apps.analytics.engine import compute_fund_analytics
from apps.analytics.models import FundAnalytics
from apps.funds.models import Fund, NAVRecord


@pytest.mark.django_db
def test_analytics_cagr_and_percentiles():
    fund = Fund.objects.create(
        scheme_code="TEST1",
        scheme_name="Test Fund",
        amc="Test AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    NAVRecord.objects.bulk_create(
        [
            NAVRecord(fund=fund, date=date(2021, 1, 1), nav=100),
            NAVRecord(fund=fund, date=date(2022, 1, 1), nav=110),
        ]
    )

    results = compute_fund_analytics(fund.scheme_code)
    window_result = results[FundAnalytics.WINDOW_1Y]

    assert window_result.status == "ok"
    assert window_result.rolling_min == pytest.approx(10.0)
    assert window_result.rolling_max == pytest.approx(10.0)
    assert window_result.rolling_median == pytest.approx(10.0)
    assert window_result.rolling_p25 == pytest.approx(10.0)
    assert window_result.rolling_p75 == pytest.approx(10.0)
    assert window_result.cagr_median == pytest.approx(10.0)


@pytest.mark.django_db
def test_analytics_max_drawdown():
    fund = Fund.objects.create(
        scheme_code="TEST2",
        scheme_name="Drawdown Fund",
        amc="Test AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    NAVRecord.objects.bulk_create(
        [
            NAVRecord(fund=fund, date=date(2021, 1, 1), nav=100),
            NAVRecord(fund=fund, date=date(2021, 2, 1), nav=80),
            NAVRecord(fund=fund, date=date(2021, 3, 1), nav=60),
            NAVRecord(fund=fund, date=date(2022, 1, 1), nav=120),
        ]
    )

    results = compute_fund_analytics(fund.scheme_code)
    window_result = results[FundAnalytics.WINDOW_1Y]

    assert window_result.status == "ok"
    assert window_result.max_drawdown == pytest.approx(-40.0)


@pytest.mark.django_db
def test_analytics_insufficient_history():
    fund = Fund.objects.create(
        scheme_code="TEST3",
        scheme_name="Short Fund",
        amc="Test AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    start = date(2021, 1, 1)
    nav_records = []
    for i in range(0, 366 * 2, 30):
        nav_records.append(
            NAVRecord(
                fund=fund,
                date=start + timedelta(days=i),
                nav=100 + i / 10,
            )
        )
    NAVRecord.objects.bulk_create(nav_records)

    results = compute_fund_analytics(fund.scheme_code)
    window_result = results[FundAnalytics.WINDOW_3Y]

    assert window_result.status == "insufficient_history"
    assert window_result.rolling_min is None
    assert window_result.rolling_max is None
    assert window_result.rolling_median is None
