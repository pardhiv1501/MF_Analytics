from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Fund",
            fields=[
                ("scheme_code", models.CharField(max_length=32, primary_key=True)),
                ("scheme_name", models.TextField()),
                ("amc", models.CharField(max_length=255)),
                ("category", models.CharField(max_length=255)),
                ("inception_date", models.DateField(blank=True, null=True)),
                ("latest_nav", models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True)),
                ("latest_nav_date", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="NAVRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("nav", models.DecimalField(decimal_places=4, max_digits=12)),
                (
                    "fund",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="nav_records",
                        to="funds.fund",
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(fields=["fund", "-date"], name="navrecord_fund_date_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("fund", "date"), name="navrecord_unique_fund_date"),
                ],
            },
        ),
    ]
