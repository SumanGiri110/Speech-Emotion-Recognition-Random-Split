from fastapi import APIRouter, Request
from app.core.config import AppConfig

router = APIRouter()

@router.get("/frontend")
async def frontend_config(request: Request):
    cfg = request.app.state.config
    frontend_cfg = cfg.frontend_config.model_dump()
    frontend_cfg["analysis_settings"] = {
        "detection_interval_ms": cfg.websocket.detection_interval_ms,
        "low_confidence_neutral_threshold": cfg.thresholds.low_confidence_neutral_threshold,
        "min_display_confidence": cfg.thresholds.min_display_confidence,
    }
    return frontend_cfg

