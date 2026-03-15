from django.core.management.base import BaseCommand
from django.db import transaction

from apps.funds.models import Fund

TRACKED_SCHEMES = [
    {
        "scheme_code": "120503",
        "amc": "ICICI Prudential",
        "category": "Equity: Mid Cap Direct Growth",
        "scheme_name": "ICICI Prudential Midcap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "125354",
        "amc": "ICICI Prudential",
        "category": "Equity: Small Cap Direct Growth",
        "scheme_name": "ICICI Prudential Smallcap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "119598",
        "amc": "HDFC",
        "category": "Equity: Mid Cap Direct Growth",
        "scheme_name": "HDFC Mid-Cap Opportunities Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "118989",
        "amc": "HDFC",
        "category": "Equity: Small Cap Direct Growth",
        "scheme_name": "HDFC Small Cap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "120465",
        "amc": "Axis",
        "category": "Equity: Mid Cap Direct Growth",
        "scheme_name": "Axis Midcap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "125494",
        "amc": "Axis",
        "category": "Equity: Small Cap Direct Growth",
        "scheme_name": "Axis Small Cap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "125497",
        "amc": "SBI",
        "category": "Equity: Mid Cap Direct Growth",
        "scheme_name": "SBI Magnum Midcap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "125350",
        "amc": "SBI",
        "category": "Equity: Small Cap Direct Growth",
        "scheme_name": "SBI Small Cap Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "118778",
        "amc": "Kotak Mahindra",
        "category": "Equity: Mid Cap Direct Growth",
        "scheme_name": "Kotak Emerging Equity Fund - Direct Plan - Growth",
    },
    {
        "scheme_code": "120716",
        "amc": "Kotak Mahindra",
        "category": "Equity: Small Cap Direct Growth",
        "scheme_name": "Kotak Small Cap Fund - Direct Plan - Growth",
    },
]


class Command(BaseCommand):
    help = "Seed the Fund table with tracked mutual fund schemes."

    def handle(self, *args, **options) -> None:
        funds = [
            Fund(
                scheme_code=scheme["scheme_code"],
                scheme_name=scheme["scheme_name"],
                amc=scheme["amc"],
                category=scheme["category"],
                inception_date=scheme.get("inception_date"),
            )
            for scheme in TRACKED_SCHEMES
        ]

        with transaction.atomic():
            Fund.objects.bulk_create(
                funds,
                ignore_conflicts=True,
            )

        self.stdout.write(self.style.SUCCESS(f"Seeded {len(funds)} funds."))
