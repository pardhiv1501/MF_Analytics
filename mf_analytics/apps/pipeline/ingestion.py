from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterable

import httpx
from django.conf import settings

from apps.funds.models import Fund, NAVRecord

from .rate_limiter import MFAPIRateLimiter

MFAPI_BASE_URL = "https://api.mfapi.in/mf"
NAV_DATE_FORMAT = "%d-%m-%Y"


def fetch_nav_data(
    scheme_code: str,
    client: httpx.Client,
    rate_limiter: MFAPIRateLimiter,
) -> dict[datetime.date, Decimal]:
    rate_limiter.acquire()
    response = client.get(f"{MFAPI_BASE_URL}/{scheme_code}")
    response.raise_for_status()
    payload = response.json()
    raw_entries = payload.get("data")
    if not isinstance(raw_entries, list):
        raise ValueError(f"Invalid mfapi response for {scheme_code}: missing data list")
    return parse_nav_entries(raw_entries)


def parse_nav_entries(raw_entries: Iterable[dict]) -> dict[datetime.date, Decimal]:
    nav_by_date: dict[datetime.date, Decimal] = {}
    for entry in raw_entries:
        date_str = entry.get("date")
        nav_str = entry.get("nav")
        if not date_str or nav_str is None:
            continue
        try:
            nav_date = datetime.strptime(date_str, NAV_DATE_FORMAT).date()
            nav_value = Decimal(str(nav_str))
        except (ValueError, InvalidOperation, TypeError):
            continue
        nav_by_date[nav_date] = nav_value
    return nav_by_date


def filter_nav_by_date(
    nav_by_date: dict[datetime.date, Decimal],
    min_date: datetime.date | None,
) -> dict[datetime.date, Decimal]:
    if min_date is None:
        return nav_by_date
    return {nav_date: nav for nav_date, nav in nav_by_date.items() if nav_date >= min_date}


def upsert_nav_records(
    fund: Fund,
    nav_by_date: dict[datetime.date, Decimal],
) -> tuple[int, int]:
    if not nav_by_date:
        return 0, 0

    dates = list(nav_by_date.keys())
    existing = NAVRecord.objects.filter(fund=fund, date__in=dates).only("id", "date", "nav")
    existing_by_date = {record.date: record for record in existing}

    new_records: list[NAVRecord] = []
    update_records: list[NAVRecord] = []
    for nav_date, nav_value in nav_by_date.items():
        existing_record = existing_by_date.get(nav_date)
        if existing_record is None:
            new_records.append(NAVRecord(fund=fund, date=nav_date, nav=nav_value))
        elif existing_record.nav != nav_value:
            existing_record.nav = nav_value
            update_records.append(existing_record)

    if new_records:
        NAVRecord.objects.bulk_create(new_records, ignore_conflicts=True)
    if update_records:
        NAVRecord.objects.bulk_update(update_records, ["nav"])

    return len(new_records), len(update_records)


def latest_nav_from_entries(
    nav_by_date: dict[datetime.date, Decimal],
) -> tuple[datetime.date, Decimal] | None:
    if not nav_by_date:
        return None
    latest_date = max(nav_by_date)
    return latest_date, nav_by_date[latest_date]


def get_http_client() -> httpx.Client:
    timeout = httpx.Timeout(settings.MFAPI_TIMEOUT_SECONDS)
    return httpx.Client(timeout=timeout)
