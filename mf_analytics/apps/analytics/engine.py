from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable

import numpy as np
import pandas as pd

from apps.funds.models import NAVRecord

WINDOWS_YEARS = {
    "1Y": 1,
    "3Y": 3,
    "5Y": 5,
    "10Y": 10,
}


@dataclass(frozen=True)
class WindowResult:
    status: str
    rolling_min: float | None
    rolling_max: float | None
    rolling_median: float | None
    rolling_p25: float | None
    rolling_p75: float | None
    max_drawdown: float | None
    cagr_min: float | None
    cagr_max: float | None
    cagr_median: float | None
    rolling_periods_analyzed: int
    data_start: date | None
    data_end: date | None
    total_days: int | None
    nav_data_points: int | None


def load_nav_series(fund_id: str) -> pd.Series:
    records = list(
        NAVRecord.objects.filter(fund_id=fund_id)
        .order_by("date")
        .values_list("date", "nav")
    )
    if not records:
        return pd.Series(dtype=float)
    dates = [pd.Timestamp(record[0]) for record in records]
    values = [float(record[1]) for record in records]
    series = pd.Series(values, index=pd.DatetimeIndex(dates))
    return series.sort_index()


def compute_max_drawdown(nav_series: pd.Series) -> float:
    peak = float(nav_series.iloc[0])
    max_dd = 0.0
    for nav in nav_series:
        nav_value = float(nav)
        if nav_value > peak:
            peak = nav_value
        drawdown = (nav_value - peak) / peak
        if drawdown < max_dd:
            max_dd = drawdown
    return max_dd * 100.0


def compute_rolling_returns(nav_series: pd.Series, window_years: int) -> list[float]:
    window_days = window_years * 365
    returns: list[float] = []
    last_date = nav_series.index[-1] if not nav_series.empty else None
    for nav_date, nav_value in nav_series.items():
        if nav_value <= 0:
            continue
        target_date = nav_date + pd.Timedelta(days=window_days)
        if last_date is not None and target_date > last_date:
            continue
        future_nav = nav_series.asof(target_date)
        if pd.isna(future_nav):
            continue
        cagr = (float(future_nav) / float(nav_value)) ** (1 / window_years) - 1
        returns.append(cagr * 100.0)
    return returns


def _nav_range(nav_series: pd.Series) -> tuple[date | None, date | None, int | None]:
    if nav_series.empty:
        return None, None, None
    start_date = nav_series.index[0].date()
    end_date = nav_series.index[-1].date()
    total_days = (end_date - start_date).days
    return start_date, end_date, total_days


def compute_window_result(nav_series: pd.Series, window_years: int) -> WindowResult:
    data_start, data_end, total_days = _nav_range(nav_series)
    nav_data_points = int(nav_series.size)
    window_days = window_years * 365

    if nav_series.empty or total_days is None or total_days < window_days:
        return WindowResult(
            status="insufficient_history",
            rolling_min=None,
            rolling_max=None,
            rolling_median=None,
            rolling_p25=None,
            rolling_p75=None,
            max_drawdown=None,
            cagr_min=None,
            cagr_max=None,
            cagr_median=None,
            rolling_periods_analyzed=0,
            data_start=data_start,
            data_end=data_end,
            total_days=total_days,
            nav_data_points=nav_data_points if nav_series.size else 0,
        )

    rolling_returns = compute_rolling_returns(nav_series, window_years)
    if not rolling_returns:
        return WindowResult(
            status="insufficient_history",
            rolling_min=None,
            rolling_max=None,
            rolling_median=None,
            rolling_p25=None,
            rolling_p75=None,
            max_drawdown=None,
            cagr_min=None,
            cagr_max=None,
            cagr_median=None,
            rolling_periods_analyzed=0,
            data_start=data_start,
            data_end=data_end,
            total_days=total_days,
            nav_data_points=nav_data_points,
        )

    rolling_array = np.asarray(rolling_returns, dtype=float)
    rolling_min = float(np.min(rolling_array))
    rolling_max = float(np.max(rolling_array))
    rolling_median = float(np.median(rolling_array))
    rolling_p25 = float(np.percentile(rolling_array, 25))
    rolling_p75 = float(np.percentile(rolling_array, 75))
    max_drawdown = compute_max_drawdown(nav_series)

    return WindowResult(
        status="ok",
        rolling_min=rolling_min,
        rolling_max=rolling_max,
        rolling_median=rolling_median,
        rolling_p25=rolling_p25,
        rolling_p75=rolling_p75,
        max_drawdown=max_drawdown,
        cagr_min=rolling_min,
        cagr_max=rolling_max,
        cagr_median=rolling_median,
        rolling_periods_analyzed=int(rolling_array.size),
        data_start=data_start,
        data_end=data_end,
        total_days=total_days,
        nav_data_points=nav_data_points,
    )


def compute_fund_analytics(fund_id: str) -> dict[str, WindowResult]:
    nav_series = load_nav_series(fund_id)
    results: dict[str, WindowResult] = {}
    for window_label, window_years in WINDOWS_YEARS.items():
        results[window_label] = compute_window_result(nav_series, window_years)
    return results
