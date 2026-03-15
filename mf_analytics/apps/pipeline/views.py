from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pipeline.models import PipelineState, SyncJob
from apps.pipeline.serializers import PipelineStateSerializer, SyncJobSerializer
from apps.pipeline.tasks import run_incremental_sync


class SyncTriggerView(APIView):
    def post(self, request) -> Response:
        job = SyncJob.objects.create(
            triggered_by=SyncJob.TRIGGER_MANUAL,
            status=SyncJob.STATUS_QUEUED,
        )
        run_incremental_sync.delay(str(job.job_id))
        return Response(
            {"job_id": str(job.job_id), "status": job.status},
            status=status.HTTP_200_OK,
        )


class SyncStatusView(APIView):
    def get(self, request) -> Response:
        latest_job = SyncJob.objects.order_by("-started_at").first()
        pipeline_states = PipelineState.objects.select_related("fund").order_by("fund__scheme_code")

        job_data = SyncJobSerializer(latest_job).data if latest_job else None
        state_data = PipelineStateSerializer(pipeline_states, many=True).data

        return Response(
            {"latest_job": job_data, "pipeline_states": state_data},
            status=status.HTTP_200_OK,
        )
