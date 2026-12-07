import pytest
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry

from services.model_service.main import create_app
from services.model_service.runtime import Runtime, ignore_event


def test_health_in_smoke_mode():
    runtime = Runtime(
        rollout_percent=20,
        smoke_test_mode=True,
        store=None,
        models={},
        record_event=ignore_event,
    )
    application = create_app(
        runtime_loader=lambda: runtime,
        registry=CollectorRegistry(),
    )

    with TestClient(application) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "smoke_test_mode": True,
        "available_model_versions": [],
        "rollout_percent_v2": 20,
    }


def test_health_with_loaded_models(api):
    response = api.client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "smoke_test_mode": False,
        "available_model_versions": ["v1", "v2"],
        "rollout_percent_v2": 0,
    }


@pytest.mark.parametrize(
    ("percent", "version", "score"),
    [
        (0, "v1", 0.25),
        (100, "v2", 0.75),
    ],
)
def test_prediction_uses_runtime_rollout(api, percent, version, score):
    api.runtime.rollout_percent = percent

    response = api.client.post(
        "/predict",
        json={"user_id": 7, "item_id": 9},
        headers={"X-Request-ID": "regression"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["request_id"] == "regression"
    assert response.headers["X-Request-ID"] == "regression"
    assert body["user_id"] == 7
    assert body["item_id"] == 9
    assert body["model_version"] == version
    assert body["click_probability"] == score
    assert body["prediction"] == int(score >= 0.5)

    selected = api.models[version]
    assert len(selected.inputs) == 2
    for values in selected.inputs:
        assert values.tolist() == [[7, 6, 5, 4, 3, 2, 1]]

    other_version = "v2" if version == "v1" else "v1"
    assert api.models[other_version].inputs == []
    assert len(api.events) == 1
    assert api.events[0]["status"] == "success"


def test_missing_features_returns_404(api):
    api.store.data.clear()

    response = api.client.post(
        "/predict",
        json={"user_id": 7, "item_id": 9},
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Missing online features for entity",
    }
    assert len(api.events) == 1
    assert api.events[0]["status"] == "missing_features"


def test_logging_failure_preserves_prediction(api):
    def fail_to_record(_payload):
        raise RuntimeError("database unavailable")

    api.runtime.record_event = fail_to_record

    response = api.client.post(
        "/predict",
        json={"user_id": 7, "item_id": 9},
    )

    assert response.status_code == 200