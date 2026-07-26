from typing import Dict, Optional
import numpy as np
import os
import logging
from PIL import Image
import io
import asyncio
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

USE_GPU = os.getenv("USE_GPU", "false").lower() == "true"

# Shared thread pool — DeepFace/TF is CPU-bound and blocking
_executor = ThreadPoolExecutor(max_workers=2)


def shutdown_video_executor() -> None:
    """Gracefully release threadpool resources on app shutdown."""
    try:
        _executor.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass


class VideoEmotionModel:
    """
    Video emotion recognition using DeepFace.

    CPU mode (default, USE_GPU=false):
        TensorFlow runs on CPU only. ~200-800ms/frame depending on hardware.
        Good enough for 1-2 fps emotion sampling which is all you need.

    GPU mode (USE_GPU=true):
        Set USE_GPU=true in .env. TensorFlow will use available CUDA GPU.
        Requires CUDA toolkit + cuDNN installed separately.
        ~20-50ms/frame on a mid-range GPU.

    Detects 7 emotions: angry, disgust, fear, happy, sad, surprise, neutral.
    Model weights (~6MB) are auto-downloaded to ~/.deepface/weights/ on first run.
    """

    def __init__(self, onnx_path: Optional[str] = None):
        self.model_loaded = False
        self.fer_available = False
        self._fer_detector = None
        self._fer_labels = ["angry", "disgust", "fear", "happy", "sad", "surprise", "neutral"]
        self._load_model()

    def _load_model(self):
        try:
            from fer import FER
            # FER with mtcnn=True can be more accurate but slower and may require extra deps.
            use_mtcnn = os.getenv("FER_MTCNN", "false").lower() == "true"
            self._fer_detector = FER(mtcnn=use_mtcnn)
            self.fer_available = True
            self.model_loaded = True
            logger.info(f"FER emotion model loaded successfully (mtcnn={use_mtcnn})")

        except ImportError as e:
            logger.error(
                f"FER import failed: {e}. "
                "This can also indicate a missing/incompatible FER dependency (tensorflow/keras/opencv), "
                "not just the fer package itself.",
                exc_info=True,
            )
        except Exception as e:
            logger.error(f"Failed to load FER model: {e}", exc_info=True)

    # ── Public async interface ────────────────────────────────────────────

    async def infer(self, frame_bytes: bytes) -> Dict[str, float]:
        """
        Async entry point. Runs synchronous FER inference in a thread
        so the event loop (and WebSocket ping/pong) stays responsive.
        """
        if not self.model_loaded or not self.fer_available:
            return self._fallback_inference(frame_bytes)

        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(_executor, self._sync_infer, frame_bytes)
        except Exception as e:
            logger.warning(f"Video infer executor error: {e}")
            return self._fallback_inference(frame_bytes)

    # ── Synchronous inference (runs in thread pool) ───────────────────────

    def _sync_infer(self, frame_bytes: bytes) -> Dict[str, float]:
        try:
            img = self._bytes_to_pil(frame_bytes)
            arr = np.array(img)
            # FER expects RGB numpy array.
            detections = self._fer_detector.detect_emotions(arr) if self._fer_detector else []
            if not detections:
                return self._neutral()

            # Pick the most confident detected face.
            best = max(detections, key=lambda d: max((d.get("emotions") or {"neutral": 0.0}).values()))
            raw = best.get("emotions") or {}

            # If confidence is too low, return neutral to avoid spurious angry bias.
            top_conf = max(raw.values()) if raw else 0.0
            if top_conf < 0.25:
                return self._neutral()

            return self._normalize(raw)

        except Exception as e:
            logger.warning(f"FER _sync_infer failed: {e}")
            return self._fallback_inference(frame_bytes)

    # ── Helpers ───────────────────────────────────────────────────────────

    def _bytes_to_pil(self, frame_bytes: bytes) -> Image.Image:
        return Image.open(io.BytesIO(frame_bytes)).convert("RGB")

    def _normalize(self, raw: Dict[str, float]) -> Dict[str, float]:
        """Convert FER outputs to probabilities summing to 1 with full label set."""
        total = sum(float(v or 0.0) for v in raw.values())
        if total <= 0:
            return self._neutral()
        out = {k: 0.0 for k in self._fer_labels}
        for k, v in raw.items():
            kk = str(k).lower()
            if kk in out:
                out[kk] = float(v or 0.0) / total
        return out

    def _fallback_inference(self, frame_bytes: bytes) -> Dict[str, float]:
        """
        Pixel-statistics fallback used when DeepFace is unavailable.
        Not accurate — just keeps the pipeline alive.
        """
        try:
            img = self._bytes_to_pil(frame_bytes)
            arr = np.array(img).astype(np.float32) / 255.0
            brightness = float(arr.mean())
            contrast = float(arr.std())

            neutral  = max(0.30, 1.0 - brightness * 0.40)
            happy    = min(0.40, brightness * 0.35 + contrast * 0.15)
            angry    = min(0.20, contrast * 0.30)
            sad      = min(0.20, (1.0 - brightness) * 0.30)
            fear     = min(0.10, contrast * 0.10)
            surprise = min(0.15, contrast * 0.15)
            disgust  = min(0.05, (1.0 - brightness) * 0.05)

            total = neutral + happy + angry + sad + fear + surprise + disgust
            return {
                "neutral":  neutral  / total,
                "happy":    happy    / total,
                "angry":    angry    / total,
                "sad":      sad      / total,
                "fear":     fear     / total,
                "surprise": surprise / total,
                "disgust":  disgust  / total,
            }
        except Exception:
            return self._neutral()

    def _neutral(self) -> Dict[str, float]:
        return {
            "neutral": 0.80, "happy": 0.10, "angry": 0.02,
            "sad": 0.03, "fear": 0.02, "surprise": 0.02, "disgust": 0.01,
        }