from rest_framework import serializers

from apps.pipeline.models import PipelineState, SyncJob


class SyncJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncJob
        fields = [
            "job_id",
            "triggered_by",
            "status",
            "started_at",
            "finished_at",
            "funds_processed",
            "navs_inserted",
        ]


class PipelineStateSerializer(serializers.ModelSerializer):
    fund_code = serializers.CharField(source="fund.scheme_code", read_only=True)

    class Meta:
        model = PipelineState
        fields = [
            "fund_code",
            "backfill_complete",
            "last_synced_date",
            "last_sync_status",
            "error_message",
            "updated_at",
        ]
