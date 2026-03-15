from django.urls import path

from apps.analytics.views import FundAnalyticsView
from apps.funds.views import FundDetailView, FundListView, FundRankView

urlpatterns = [
    path("", FundListView.as_view(), name="fund-list"),
    path("rank/", FundRankView.as_view(), name="fund-rank"),
    path("<str:code>/", FundDetailView.as_view(), name="fund-detail"),
    path("<str:code>/analytics/", FundAnalyticsView.as_view(), name="fund-analytics"),
]
