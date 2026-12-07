from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from services.model_service.main import MODEL_COLUMNS, create_app
from services.model_service.runtime import Runtime


class FakeStore:
    def __init__(self):
        self.data = {
            column: [float(index)]
            for index, column in enumerate(reversed(MODEL_COLUMNS), start=1)
        }
        self.calls = []
        self.error = None

    def get_online_features(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self

    def to_dict(self):
        return self.data


class FakeModel:
    def __init__(self, probability):
        self.probability = probability
        self.inputs = []

    def predict_proba(self, values):
        self.inputs.append(values.copy())
        return np.array([[1 - self.probability, self.probability]])

    def predict(self, values):
        self.inputs.append(values.copy())
        return np.array([int(self.probability >= 0.5)])


@pytest.fixture
def api():
    store = FakeStore()
    models = {
        "v1": FakeModel(0.25),
        "v2": FakeModel(0.75),
    }
    events = []
    runtime = Runtime(
        rollout_percent=0,
        smoke_test_mode=False,
        store=store,
        models=models,
        record_event=events.append,
    )
    application = create_app(
        runtime_loader=lambda: runtime,
        registry=CollectorRegistry(),
    )

    with TestClient(application) as client:
        yield SimpleNamespace(
            client=client,
            runtime=runtime,
            store=store,
            models=models,
            events=events,
        )