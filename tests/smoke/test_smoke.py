import os

import requests

BASE_URL = os.getenv(
    "MODEL_SERVICE_URL",
    "http://127.0.0.1:8001",
).rstrip("/")


def test_health():
    response = requests.get(f"{BASE_URL}/health", timeout=3)

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "smoke_test_mode": True,
        "available_model_versions": [],
        "rollout_percent_v2": 20,
    }


def test_metrics():
    health = requests.get(f"{BASE_URL}/health", timeout=3)
    assert health.status_code == 200

    response = requests.get(f"{BASE_URL}/metrics", timeout=3)

    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_prediction_disabled():
    response = requests.post(
        f"{BASE_URL}/predict",
        json={"user_id": 7, "item_id": 9},
        timeout=3,
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Predict disabled in smoke test mode",
    }