import django_filters

from apps.funds.models import Fund


class FundFilter(django_filters.FilterSet):
    class Meta:
        model = Fund
        fields = ["category", "amc"]
