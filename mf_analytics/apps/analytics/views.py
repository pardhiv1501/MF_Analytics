from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import FundAnalytics
from apps.analytics.serializers import FundAnalyticsSerializer
from apps.funds.models import Fund


class FundAnalyticsView(APIView):
    def get(self, request, code: str) -> Response:
        window = request.query_params.get("window")
        if not window:
            return Response({"detail": "window is required"}, status=status.HTTP_400_BAD_REQUEST)

        if window not in dict(FundAnalytics.WINDOW_CHOICES):
            return Response({"detail": "invalid window"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            fund = Fund.objects.get(pk=code)
        except Fund.DoesNotExist:
            return Response({"detail": "fund not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            analytics = FundAnalytics.objects.get(fund=fund, window=window)
        except FundAnalytics.DoesNotExist:
            return Response(
                {
                    "status": "pending",
                    "fund_code": fund.scheme_code,
                    "window": window,
                },
                status=status.HTTP_200_OK,
            )

        if analytics.status == FundAnalytics.STATUS_INSUFFICIENT:
            return Response(
                {
                    "status": "insufficient_history",
                    "fund_code": fund.scheme_code,
                    "window": window,
                },
                status=status.HTTP_200_OK,
            )

        data = FundAnalyticsSerializer(analytics).data
        data["fund_code"] = fund.scheme_code
        return Response(data, status=status.HTTP_200_OK)
