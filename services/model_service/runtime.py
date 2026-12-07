import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .routing import get_rollout_percent


@dataclass
class Runtime:
    rollout_percent: int
    smoke_test_mode: bool
    store: Any
    models: dict[str, Any]
    record_event: Callable[[dict], None]


def ignore_event(payload: dict) -> None:
    pass


def load_runtime() -> Runtime:
    rollout_percent = get_rollout_percent()
    smoke_test_mode = (
        os.getenv("SMOKE_TEST_MODE", "false").lower() == "true"
    )

    if smoke_test_mode:
        return Runtime(
            rollout_percent=rollout_percent,
            smoke_test_mode=True,
            store=None,
            models={},
            record_event=ignore_event,
        )

    import joblib
    from feast import FeatureStore

    from .db import (
        ensure_inference_events_table,
        insert_inference_event,
    )

    store = FeatureStore(
        repo_path=os.getenv("FEATURE_REPO", "/app/feature_store")
    )
    models = {
        "v1": joblib.load(
            "/app/services/model_training/models/model.joblib"
        ),
        "v2": joblib.load(
            "/app/services/model_training/models/model_2.joblib"
        ),
    }
    ensure_inference_events_table()

    return Runtime(
        rollout_percent=rollout_percent,
        smoke_test_mode=False,
        store=store,
        models=models,
        record_event=insert_inference_event,
    )