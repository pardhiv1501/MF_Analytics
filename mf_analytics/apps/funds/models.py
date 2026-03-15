from django.db import models


class Fund(models.Model):
    scheme_code = models.CharField(max_length=32, primary_key=True)
    scheme_name = models.TextField()
    amc = models.CharField(max_length=255)
    category = models.CharField(max_length=255)
    inception_date = models.DateField(null=True, blank=True)
    latest_nav = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    latest_nav_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.scheme_code} - {self.scheme_name}"


class NAVRecord(models.Model):
    fund = models.ForeignKey(Fund, on_delete=models.CASCADE, related_name="nav_records")
    date = models.DateField()
    nav = models.DecimalField(max_digits=12, decimal_places=4)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fund", "date"], name="navrecord_unique_fund_date"),
        ]
        indexes = [
            models.Index(fields=["fund", "-date"], name="navrecord_fund_date_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.fund_id} @ {self.date}"
