from rest_framework import serializers

from apps.analytics.models import FundAnalytics


class FundAnalyticsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FundAnalytics
        fields = [
            "window",
            "status",
            "rolling_min",
            "rolling_max",
            "rolling_median",
            "rolling_p25",
            "rolling_p75",
            "max_drawdown",
            "cagr_min",
            "cagr_max",
            "cagr_median",
            "rolling_periods_analyzed",
            "data_start",
            "data_end",
            "total_days",
            "nav_data_points",
            "computed_at",
        ]
