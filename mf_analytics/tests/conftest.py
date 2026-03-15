import pytest


@pytest.fixture(autouse=True)
def _configure_test_settings(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_EAGER_PROPAGATES = True
    settings.REDIS_URL = "redis://localhost:6379/9"
    return settings
