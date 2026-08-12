import os
import logging

logger = logging.getLogger("celery_app")

try:
    from celery import Celery
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    celery_app = Celery(
        "c_lab_tasks",
        broker=REDIS_URL,
        backend=REDIS_URL,
    )

    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_always_eager=True,
        task_eager_propagates=True,
    )
except ImportError:
    logger.info("Celery package not installed. Initializing MockCeleryApp adapter fallback.")

    class MockCeleryConf:
        def update(self, **kwargs):
            pass

    class MockCeleryApp:
        def __init__(self, name: str = "c_lab_tasks"):
            self.name = name
            self.conf = MockCeleryConf()

        def task(self, *args, **kwargs):
            def decorator(fn):
                def delay(*fn_args, **fn_kwargs):
                    return fn(*fn_args, **fn_kwargs)
                fn.delay = delay
                return fn
            return decorator

    celery_app = MockCeleryApp("c_lab_tasks")
