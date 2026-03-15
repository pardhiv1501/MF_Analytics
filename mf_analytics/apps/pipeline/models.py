import uuid

from django.db import models

from apps.funds.models import Fund


class PipelineState(models.Model):
    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_DONE = "done"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_PENDING, "pending"),
        (STATUS_RUNNING, "running"),
        (STATUS_DONE, "done"),
        (STATUS_FAILED, "failed"),
    ]

    fund = models.OneToOneField(Fund, on_delete=models.CASCADE, related_name="pipeline_state")
    backfill_complete = models.BooleanField(default=False)
    last_synced_date = models.DateField(null=True, blank=True)
    last_sync_status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    error_message = models.TextField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.fund_id} - {self.last_sync_status}"


class SyncJob(models.Model):
    TRIGGER_MANUAL = "manual"
    TRIGGER_SCHEDULED = "scheduled"

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_DONE = "done"
    STATUS_FAILED = "failed"

    TRIGGER_CHOICES = [
        (TRIGGER_MANUAL, "manual"),
        (TRIGGER_SCHEDULED, "scheduled"),
    ]

    STATUS_CHOICES = [
        (STATUS_QUEUED, "queued"),
        (STATUS_RUNNING, "running"),
        (STATUS_DONE, "done"),
        (STATUS_FAILED, "failed"),
    ]

    job_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    triggered_by = models.CharField(max_length=16, choices=TRIGGER_CHOICES)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    funds_processed = models.IntegerField(default=0)
    navs_inserted = models.IntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.job_id} - {self.status}"
