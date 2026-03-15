from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("funds", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="FundAnalytics",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "window",
                    models.CharField(
                        choices=[("1Y", "1Y"), ("3Y", "3Y"), ("5Y", "5Y"), ("10Y", "10Y")],
                        max_length=3,
                    ),
                ),
                ("rolling_min", models.FloatField(blank=True, null=True)),
                ("rolling_max", models.FloatField(blank=True, null=True)),
                ("rolling_median", models.FloatField(blank=True, null=True)),
                ("rolling_p25", models.FloatField(blank=True, null=True)),
                ("rolling_p75", models.FloatField(blank=True, null=True)),
                ("max_drawdown", models.FloatField(blank=True, null=True)),
                ("cagr_min", models.FloatField(blank=True, null=True)),
                ("cagr_max", models.FloatField(blank=True, null=True)),
                ("cagr_median", models.FloatField(blank=True, null=True)),
                ("rolling_periods_analyzed", models.IntegerField(default=0)),
                ("data_start", models.DateField(blank=True, null=True)),
                ("data_end", models.DateField(blank=True, null=True)),
                ("total_days", models.IntegerField(blank=True, null=True)),
                ("nav_data_points", models.IntegerField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("ok", "ok"), ("insufficient_history", "insufficient_history")],
                        default="ok",
                        max_length=32,
                    ),
                ),
                ("computed_at", models.DateTimeField(auto_now=True)),
                (
                    "fund",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="analytics",
                        to="funds.fund",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("fund", "window"), name="fundanalytics_unique_fund_window"),
                ],
            },
        ),
    ]
