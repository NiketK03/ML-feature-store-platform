import hashlib
import os


def get_rollout_percent() -> int:
    return int(os.getenv("ROLLOUT_PERCENT", "20"))

def choose_model_version(user_id: int, rollout_percent: int | None = None) -> str:
    percent = (get_rollout_percent() if rollout_percent is None else rollout_percent)
    bucket = int(hashlib.md5(str(user_id).encode()).hexdigest(), 16) % 100
    return "v2" if bucket < percent else "v1"
