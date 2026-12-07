import logging
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager

import numpy as np
from fastapi import APIRouter, FastAPI, HTTPException, Request
from prometheus_client import CollectorRegistry
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

from .middleware import RequestLoggingMiddleware
from .routing import choose_model_version
from .runtime import Runtime, load_runtime

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("model_service")


router = APIRouter()


FEATURE_REFS = [
    "user_features:views_7d",
    "user_features:clicks_7d",
    "user_features:ctr_7d",
    "user_features:views_1h",
    "item_features:views_7d",
    "item_features:clicks_7d",
    "item_features:ctr_7d",
]


MODEL_COLUMNS = [
    "user_features__views_7d",
    "user_features__clicks_7d",
    "user_features__ctr_7d",
    "user_features__views_1h",
    "item_features__views_7d",
    "item_features__clicks_7d",
    "item_features__ctr_7d",
]


class PredictionRequest(BaseModel):
    user_id: int
    item_id: int

@router.get("/health")
def health(request: Request):
    runtime = request.app.state.runtime
    return {
        "status": "healthy",
        "smoke_test_mode": runtime.smoke_test_mode,
        "available_model_versions": list(runtime.models.keys()),
        "rollout_percent_v2": runtime.rollout_percent,
    }


def safe_insert_event(runtime: Runtime, payload: dict) -> None:
    if runtime.smoke_test_mode:
        return

    try:
        runtime.record_event(payload)
    except Exception:
        logger.exception({"event": "inference_event_insert_failed", "payload": payload})


@router.post("/predict")
def predict(req: PredictionRequest, request: Request):

    runtime = request.app.state.runtime
    if runtime.smoke_test_mode:
        raise HTTPException(status_code=503, detail="Predict disabled in smoke test mode")

    request_id = getattr(request.state, "request_id", None)
    start = time.perf_counter()
    model_version = choose_model_version(req.user_id, rollout_percent=runtime.rollout_percent,)
    model = runtime.models[model_version]

    try:
        online = runtime.store.get_online_features(
            features=FEATURE_REFS,
            entity_rows=[{"user_id": req.user_id, "item_id": req.item_id}],
            full_feature_names=True,
        ).to_dict()

        values = {
            "user_features__views_7d": online.get("user_features__views_7d", [None])[0],
            "user_features__clicks_7d": online.get("user_features__clicks_7d", [None])[0],
            "user_features__ctr_7d": online.get("user_features__ctr_7d", [None])[0],
            "user_features__views_1h": online.get("user_features__views_1h", [None])[0],
            "item_features__views_7d": online.get("item_features__views_7d", [None])[0],
            "item_features__clicks_7d": online.get("item_features__clicks_7d", [None])[0],
            "item_features__ctr_7d": online.get("item_features__ctr_7d", [None])[0],
        }

        if any(values[c] is None for c in MODEL_COLUMNS):
            latency_ms = round((time.perf_counter() - start) * 1000, 2)

            safe_insert_event(
                runtime,
                {
                    "request_id": request_id,
                    "user_id": req.user_id,
                    "item_id": req.item_id,
                    "prediction": None,
                    "click_probability": None,
                    "model_version": model_version,
                    "latency_ms": latency_ms,
                    "status": "missing_features",
                    "error_message": "Missing online features for entity",
                }
            )

            raise HTTPException(status_code=404, detail="Missing online features for entity")

        X = np.array([[values[c] for c in MODEL_COLUMNS]], dtype=float)
        score = float(model.predict_proba(X)[0][1])
        pred = int(model.predict(X)[0])
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        safe_insert_event(
            runtime,
            {
                "request_id": request_id,
                "user_id": req.user_id,
                "item_id": req.item_id,
                "prediction": pred,
                "click_probability": score,
                "model_version": model_version,
                "latency_ms": latency_ms,
                "status": "success",
                "error_message": None,
            }
        )

        return {
            "request_id": request_id,
            "user_id": req.user_id,
            "item_id": req.item_id,
            "prediction": pred,
            "click_probability": score,
            "model_version": model_version,
            "features_used": values,
        }

    except HTTPException:
        raise

    except Exception as e:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        safe_insert_event(
            runtime,
            {
                "request_id": request_id,
                "user_id": req.user_id,
                "item_id": req.item_id,
                "prediction": None,
                "click_probability": None,
                "model_version": model_version,
                "latency_ms": latency_ms,
                "status": "error",
                "error_message": str(e),
            }
        )

        logger.exception(
            {
                "event": "prediction_failed",
                "request_id": request_id,
                "user_id": req.user_id,
                "item_id": req.item_id,
                "model_version": model_version,
            }
        )

        raise HTTPException(status_code=500, detail="Internal server error")


def create_app(
    runtime_loader: Callable[[], Runtime] = load_runtime,
    registry: CollectorRegistry | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        runtime = runtime_loader()
        application.state.runtime = runtime

        logger.info(
            {
                "event": "startup_complete",
                "smoke_test_mode": runtime.smoke_test_mode,
                "available_models": list(runtime.models.keys()),
                "rollout_percent_v2": runtime.rollout_percent,
            }
        )
        yield

    application = FastAPI(
        title="Model Service",
        lifespan=lifespan,
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.include_router(router)
    Instrumentator(registry=registry).instrument(
        application
    ).expose(application)

    return application


app = create_app()