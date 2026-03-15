from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import FundAnalytics
from apps.funds.filters import FundFilter
from apps.funds.models import Fund
from apps.funds.serializers import FundSerializer


class FundListView(ListAPIView):
    queryset = Fund.objects.all().order_by("scheme_code")
    serializer_class = FundSerializer
    filterset_class = FundFilter


class FundDetailView(RetrieveAPIView):
    queryset = Fund.objects.all()
    serializer_class = FundSerializer
    lookup_field = "scheme_code"
    lookup_url_kwarg = "code"


class FundRankView(APIView):
    def get(self, request) -> Response:
        category = request.query_params.get("category")
        window = request.query_params.get("window")
        if not category or not window:
            return Response(
                {"detail": "category and window are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if window not in dict(FundAnalytics.WINDOW_CHOICES):
            return Response({"detail": "invalid window"}, status=status.HTTP_400_BAD_REQUEST)

        sort_by = request.query_params.get("sort_by", "median_return")
        if sort_by not in {"median_return", "max_drawdown"}:
            return Response({"detail": "invalid sort_by"}, status=status.HTTP_400_BAD_REQUEST)

        limit_raw = request.query_params.get("limit", "5")
        try:
            limit = int(limit_raw)
        except ValueError:
            return Response({"detail": "invalid limit"}, status=status.HTTP_400_BAD_REQUEST)
        if limit <= 0:
            return Response({"detail": "invalid limit"}, status=status.HTTP_400_BAD_REQUEST)

        sort_field = "rolling_median" if sort_by == "median_return" else "max_drawdown"
        analytics = (
            FundAnalytics.objects.filter(
                status=FundAnalytics.STATUS_OK,
                window=window,
                fund__category=category,
            )
            .select_related("fund")
            .order_by(f"-{sort_field}")[:limit]
        )

        results = [
            {
                "scheme_code": item.fund.scheme_code,
                "scheme_name": item.fund.scheme_name,
                "amc": item.fund.amc,
                "category": item.fund.category,
                "window": item.window,
                "rolling_median": item.rolling_median,
                "max_drawdown": item.max_drawdown,
            }
            for item in analytics
        ]

        return Response(
            {"count": len(results), "results": results},
            status=status.HTTP_200_OK,
        )
