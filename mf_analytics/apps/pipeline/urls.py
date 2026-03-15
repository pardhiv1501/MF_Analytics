from django.urls import path

from apps.pipeline.views import SyncStatusView, SyncTriggerView

urlpatterns = [
    path("trigger/", SyncTriggerView.as_view(), name="sync-trigger"),
    path("status/", SyncStatusView.as_view(), name="sync-status"),
]
