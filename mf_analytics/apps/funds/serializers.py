from rest_framework import serializers

from apps.funds.models import Fund


class FundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fund
        fields = [
            "scheme_code",
            "scheme_name",
            "amc",
            "category",
            "inception_date",
            "latest_nav",
            "latest_nav_date",
        ]
