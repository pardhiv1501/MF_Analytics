"""Root URL configuration."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("funds/", include("apps.funds.urls")),
    path("sync/", include("apps.pipeline.urls")),
]
