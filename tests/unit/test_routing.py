from services.model_service.routing import choose_model_version


def test_rollout_reads_current_environment(monkeypatch):
    monkeypatch.setenv("ROLLOUT_PERCENT", "0")
    assert choose_model_version(7) == "v1"

    monkeypatch.setenv("ROLLOUT_PERCENT", "100")
    assert choose_model_version(7) == "v2"