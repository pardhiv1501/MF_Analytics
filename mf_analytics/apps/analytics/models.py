from django.db import models

from apps.funds.models import Fund


class FundAnalytics(models.Model):
    WINDOW_1Y = "1Y"
    WINDOW_3Y = "3Y"
    WINDOW_5Y = "5Y"
    WINDOW_10Y = "10Y"

    WINDOW_CHOICES = [
        (WINDOW_1Y, "1Y"),
        (WINDOW_3Y, "3Y"),
        (WINDOW_5Y, "5Y"),
        (WINDOW_10Y, "10Y"),
    ]

    STATUS_OK = "ok"
    STATUS_INSUFFICIENT = "insufficient_history"

    STATUS_CHOICES = [
        (STATUS_OK, "ok"),
        (STATUS_INSUFFICIENT, "insufficient_history"),
    ]

    fund = models.ForeignKey(Fund, on_delete=models.CASCADE, related_name="analytics")
    window = models.CharField(max_length=3, choices=WINDOW_CHOICES)
    rolling_min = models.FloatField(null=True, blank=True)
    rolling_max = models.FloatField(null=True, blank=True)
    rolling_median = models.FloatField(null=True, blank=True)
    rolling_p25 = models.FloatField(null=True, blank=True)
    rolling_p75 = models.FloatField(null=True, blank=True)
    max_drawdown = models.FloatField(null=True, blank=True)
    cagr_min = models.FloatField(null=True, blank=True)
    cagr_max = models.FloatField(null=True, blank=True)
    cagr_median = models.FloatField(null=True, blank=True)
    rolling_periods_analyzed = models.IntegerField(default=0)
    data_start = models.DateField(null=True, blank=True)
    data_end = models.DateField(null=True, blank=True)
    total_days = models.IntegerField(null=True, blank=True)
    nav_data_points = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_OK)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fund", "window"], name="fundanalytics_unique_fund_window"),
        ]

    def __str__(self) -> str:
        return f"{self.fund_id} {self.window}"
