from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from config import DETECTION_WORKER_ENABLED, HOST, PORT
from services.detection_worker import get_detection_worker
from services.inference import InferenceService
from services.record_repository import get_record_repository
from utils.logging_config import setup_logging
from utils.plc_logging import setup_plc_logging

setup_logging(level=logging.INFO)

logger = logging.getLogger(__name__)
setup_plc_logging()

app = FastAPI(title="SagSense Backend", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def startup() -> None:
    InferenceService.get_instance().load_models()
    get_record_repository().init_db()

    if DETECTION_WORKER_ENABLED:
        worker = get_detection_worker()
        worker.start()
        logger.info("DetectionWorker auto-started (PLC_MODE=%s)", __import__("config").PLC_MODE)
    else:
        logger.info(
            "DetectionWorker 未自动启动；请运行 examples/mock_plc_simulator.py 开始监测"
        )


@app.on_event("shutdown")
def shutdown() -> None:
    worker = get_detection_worker()
    if worker.is_running:
        worker.stop(wait=True, timeout=10)
    InferenceService.get_instance().release()


def main() -> None:
    import uvicorn

    uvicorn.run("app:app", host=HOST, port=PORT, reload=False)


if __name__ == "__main__":
    main()
