import time
from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.analytics.models import FundAnalytics
from apps.funds.models import Fund


@pytest.mark.django_db
def test_rank_missing_params_returns_400():
    client = APIClient()
    response = client.get("/funds/rank/")
    assert response.status_code == 400

    response = client.get("/funds/rank/?category=Equity")
    assert response.status_code == 400


@pytest.mark.django_db
def test_analytics_insufficient_history_returns_200():
    fund = Fund.objects.create(
        scheme_code="FUND1",
        scheme_name="Fund One",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    FundAnalytics.objects.create(
        fund=fund,
        window=FundAnalytics.WINDOW_1Y,
        status=FundAnalytics.STATUS_INSUFFICIENT,
    )

    client = APIClient()
    response = client.get(f"/funds/{fund.scheme_code}/analytics/?window=1Y")
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_history"


@pytest.mark.django_db
def test_analytics_unknown_scheme_returns_404():
    client = APIClient()
    response = client.get("/funds/UNKNOWN/analytics/?window=1Y")
    assert response.status_code == 404


@pytest.mark.django_db
def test_rank_excludes_insufficient_history():
    fund_ok = Fund.objects.create(
        scheme_code="FUND2",
        scheme_name="Fund Two",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    fund_insufficient = Fund.objects.create(
        scheme_code="FUND3",
        scheme_name="Fund Three",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    FundAnalytics.objects.create(
        fund=fund_ok,
        window=FundAnalytics.WINDOW_1Y,
        status=FundAnalytics.STATUS_OK,
        rolling_median=12.0,
        max_drawdown=-10.0,
    )
    FundAnalytics.objects.create(
        fund=fund_insufficient,
        window=FundAnalytics.WINDOW_1Y,
        status=FundAnalytics.STATUS_INSUFFICIENT,
    )

    client = APIClient()
    response = client.get(
        "/funds/rank/?category=Equity: Mid Cap Direct Growth&window=1Y"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["results"][0]["scheme_code"] == fund_ok.scheme_code


@pytest.mark.django_db
def test_analytics_response_time_under_200ms():
    fund = Fund.objects.create(
        scheme_code="FUND4",
        scheme_name="Fund Four",
        amc="AMC",
        category="Equity: Mid Cap Direct Growth",
    )
    FundAnalytics.objects.create(
        fund=fund,
        window=FundAnalytics.WINDOW_1Y,
        status=FundAnalytics.STATUS_OK,
        rolling_median=10.0,
        max_drawdown=-5.0,
        rolling_periods_analyzed=1,
        data_start=date(2021, 1, 1),
        data_end=date(2022, 1, 1),
        total_days=365,
        nav_data_points=2,
    )

    client = APIClient()
    start = time.time()
    response = client.get(f"/funds/{fund.scheme_code}/analytics/?window=1Y")
    elapsed = time.time() - start

    assert response.status_code == 200
    assert elapsed < 0.2
