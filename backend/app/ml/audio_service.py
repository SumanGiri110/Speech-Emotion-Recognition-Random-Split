from typing import Dict, Optional
import numpy as np
import os
import time
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor

from app.ml import ser_fused_mlp

logger = logging.getLogger(__name__)

USE_GPU = os.getenv("USE_GPU", "false").lower() == "true"

SAMPLE_RATE = 44100
N_MFCC = 13
HOP_LENGTH = 512

# Default location of the trained fused-feature MLP (model C) artifacts.
SER_MODEL_DIR = os.path.join(os.path.dirname(__file__), "models", "ser_pipeline_outputs")

# Running the model on every ~90ms websocket chunk would be wasteful — it
# needs a multi-second window anyway. Buffer audio and only re-score every
# SER_INFER_INTERVAL_SECONDS, returning the last result in between.
#
# SER_MIN_BUFFER_SECONDS is intentionally the model's full window
# (ser_fused_mlp.DURATION_SECONDS), not some smaller "good enough" value —
# scoring on a partially-filled buffer means fit_to_length() zero-pads the
# rest, so the model ends up seeing mostly silence. That produces unreliable,
# often silence/neutral-skewed predictions for no benefit; better to wait
# for a real full window than to guess early on a padded one.
SER_MIN_BUFFER_SECONDS = ser_fused_mlp.DURATION_SECONDS
SER_INFER_INTERVAL_SECONDS = 1.5

# The trained model's 8 classes -> this service's 7-key public contract.
# "calm" has no equivalent in the existing label set, so its probability
# mass is folded into "neutral".
SER_LABEL_MAP = {
    "neutral": "neutral",
    "calm": "neutral",
    "happy": "happy",
    "sad": "sad",
    "angry": "angry",
    "fearful": "fear",
    "disgust": "disgust",
    "surprised": "surprise",
}

# Shared thread pool — librosa feature extraction is CPU-bound
_executor = ThreadPoolExecutor(max_workers=2)


def shutdown_audio_executor() -> None:
    """Gracefully release threadpool resources on app shutdown."""
    try:
        _executor.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass


class AudioEmotionModel:
    """
    Audio emotion recognition using a trained fused-feature MLP (model C:
    474-dim MFCC/mel/chroma/contrast/tonnetz/pitch features -> 8-class MLP,
    see app/ml/ser_fused_mlp.py). Falls back to a librosa-heuristic
    classifier if the trained model can't be loaded.

    CPU mode (default): model inference is throttled to once every
    SER_INFER_INTERVAL_SECONDS since it needs a multi-second audio window.
    """

    EMOTIONS = ["neutral", "happy", "angry", "sad", "fear", "surprise", "disgust"]

    def __init__(self, onnx_path: Optional[str] = None):
        self.model_loaded = False
        self.librosa_available = False
        self._librosa = None
        self._use_heuristic = False
        self._use_ser_model = False
        self._ser_model = None
        self._ser_model_dir = onnx_path if onnx_path and os.path.isdir(onnx_path) else SER_MODEL_DIR
        self._ser_buffer = np.zeros(0, dtype=np.float32)
        self._last_ser_result = self._neutral()
        self._last_infer_time = 0.0
        self._load()

    def _load(self):
        try:
            import librosa
            self._librosa = librosa
            self.librosa_available = True
        except ImportError:
            logger.error(
                "librosa not installed. "
                "Run: pip install librosa --break-system-packages"
            )
            return

        try:
            self._ser_model = ser_fused_mlp.SERFusedMLPModel(self._ser_model_dir)
            self._use_ser_model = True
            self.model_loaded = True
            logger.info(f"Audio emotion model ready (fused-feature MLP, {self._ser_model_dir}).")
        except Exception as e:
            logger.warning(
                f"Could not load fused-feature MLP from {self._ser_model_dir} ({e}); "
                "falling back to librosa-heuristic classifier."
            )
            self._use_heuristic = True
            self.model_loaded = True

    # ── Public async interface ────────────────────────────────────────────

    async def infer(self, chunk_bytes: bytes) -> Dict[str, float]:
        """
        Async entry point. Runs blocking librosa extraction in a thread pool
        so the WebSocket event loop stays alive.
        """
        if not self.model_loaded or not self.librosa_available:
            return self._fallback(chunk_bytes)

        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(_executor, self._sync_infer, chunk_bytes)
        except Exception as e:
            logger.warning(f"Audio infer executor error: {e}")
            return self._fallback(chunk_bytes)

    # ── Synchronous inference (runs in thread pool) ───────────────────────

    def _sync_infer(self, chunk_bytes: bytes) -> Dict[str, float]:
        try:
            audio = self._to_float_audio(chunk_bytes)
            if len(audio) < 100:
                return self._neutral()

            if self._use_ser_model:
                return self._ser_infer(audio)

            features = self._extract_features(audio, SAMPLE_RATE)
            if features is None:
                return self._neutral()

            if self._use_heuristic:
                return self._heuristic_classify(features)

            return self._neutral()
        except Exception as e:
            logger.warning(f"Audio _sync_infer failed: {e}")
            return self._fallback(chunk_bytes)

    # ── Fused-feature MLP inference (buffered, throttled) ──────────────────

    def _ser_infer(self, audio_native: np.ndarray) -> Dict[str, float]:
        """
        audio_native: float32 PCM at SAMPLE_RATE (44100Hz) from the websocket
        chunk. Resamples into a rolling 16kHz/3s buffer and only re-runs the
        model every SER_INFER_INTERVAL_SECONDS, returning the last result
        for chunks in between (the model needs a multi-second window, so
        scoring every ~90ms chunk would be both wasteful and pointless).
        """
        try:
            resampled = self._librosa.resample(
                audio_native, orig_sr=SAMPLE_RATE, target_sr=ser_fused_mlp.SAMPLE_RATE
            )
        except Exception as e:
            logger.warning(f"Audio resample failed: {e}")
            return self._last_ser_result

        self._ser_buffer = np.concatenate([self._ser_buffer, resampled])
        if len(self._ser_buffer) > ser_fused_mlp.N_SAMPLES:
            self._ser_buffer = self._ser_buffer[-ser_fused_mlp.N_SAMPLES:]

        now = time.monotonic()
        have_min_audio = len(self._ser_buffer) >= int(ser_fused_mlp.SAMPLE_RATE * SER_MIN_BUFFER_SECONDS)
        due = (now - self._last_infer_time) >= SER_INFER_INTERVAL_SECONDS

        if have_min_audio and due:
            try:
                raw_probs = self._ser_model.predict(self._ser_buffer, sr=ser_fused_mlp.SAMPLE_RATE)
                self._last_ser_result = self._remap_labels(raw_probs)
                self._last_infer_time = now
                logger.info(
                    f"SER inference: buffer={len(self._ser_buffer)}samples "
                    f"raw={ {k: round(v, 3) for k, v in raw_probs.items()} }"
                )
            except Exception as e:
                logger.warning(f"Fused-feature MLP inference failed: {e}")
        elif not have_min_audio:
            logger.debug(f"SER buffer filling: {len(self._ser_buffer)}/{int(ser_fused_mlp.SAMPLE_RATE * SER_MIN_BUFFER_SECONDS)} samples")

        return self._last_ser_result

    def _remap_labels(self, raw_probs: Dict[str, float]) -> Dict[str, float]:
        """Maps the model's 8 classes onto this service's 7-key public contract."""
        merged = {k: 0.0 for k in self.EMOTIONS}
        for label, prob in raw_probs.items():
            key = SER_LABEL_MAP.get(label, "neutral")
            merged[key] = merged.get(key, 0.0) + prob
        return merged

    # ── Feature extraction ────────────────────────────────────────────────

    def _extract_features(self, audio: np.ndarray, sr: int) -> Optional[np.ndarray]:
        try:
            lib = self._librosa

            # Pad to minimum 0.1s
            min_len = sr // 10
            if len(audio) < min_len:
                audio = np.pad(audio, (0, min_len - len(audio)))

            # MFCCs — 13 coefficients
            mfccs = lib.feature.mfcc(y=audio, sr=sr, n_mfcc=N_MFCC, hop_length=HOP_LENGTH)
            mfcc_mean = mfccs.mean(axis=1)   # (13,)
            mfcc_std  = mfccs.std(axis=1)    # (13,)

            # Delta-MFCCs — rate of change
            delta_mean = lib.feature.delta(mfccs).mean(axis=1)  # (13,)

            # Zero crossing rate
            zcr = lib.feature.zero_crossing_rate(audio, hop_length=HOP_LENGTH)
            zcr_mean = float(zcr.mean())
            zcr_std  = float(zcr.std())

            # RMS energy
            rms = lib.feature.rms(y=audio, hop_length=HOP_LENGTH)
            rms_mean = float(rms.mean())
            rms_std  = float(rms.std())

            # Spectral centroid (normalized)
            centroid = lib.feature.spectral_centroid(y=audio, sr=sr, hop_length=HOP_LENGTH)
            centroid_norm = float(centroid.mean() / sr)

            # Spectral rolloff (normalized)
            rolloff = lib.feature.spectral_rolloff(y=audio, sr=sr, hop_length=HOP_LENGTH)
            rolloff_norm = float(rolloff.mean() / sr)

            return np.concatenate([
                mfcc_mean,    # 13
                mfcc_std,     # 13
                delta_mean,   # 13
                [zcr_mean, zcr_std, rms_mean, rms_std, centroid_norm, rolloff_norm],  # 6
            ]).astype(np.float32)  # total: 45

        except Exception as e:
            logger.error(f"Feature extraction failed: {e}")
            return None

    # ── Heuristic classifier ──────────────────────────────────────────────

    def _heuristic_classify(self, features: np.ndarray) -> Dict[str, float]:
        """
        Maps extracted audio features to emotion probabilities.
        Calibrated against speech emotion research patterns:
          - Angry:    high RMS energy + high ZCR
          - Happy:    high energy + high spectral brightness
          - Sad:      low energy + low ZCR
          - Fear:     high ZCR + moderate energy
          - Surprise: high brightness spike + moderate energy
          - Neutral:  baseline / residual
        """
        # Feature indices in the 45-dim vector:
        # [0:13]  mfcc_mean
        # [13:26] mfcc_std
        # [26:39] delta_mean
        # [37]    zcr_mean   (index within 6-element tail: offset 39-6=39? recalc below)
        # Tail starts at index 39: [zcr_mean, zcr_std, rms_mean, rms_std, centroid, rolloff]
        zcr_mean     = float(features[39])
        rms_mean     = float(features[41])
        centroid_n   = float(features[43])

        # Normalize to [0, 1] heuristically.
        # Typical speech RMS is often <= 0.05 on microphone input.
        energy      = min(1.0, rms_mean / 0.05)
        variability = min(1.0, zcr_mean * 60.0)
        brightness  = min(1.0, centroid_n * 6.0)

        angry    = min(0.70, energy * 0.45 + variability * 0.40)
        happy    = min(0.80, energy * 0.35 + brightness  * 0.45)
        sad      = min(0.65, (1.0 - energy) * 0.60 + (1.0 - variability) * 0.25)
        fear     = min(0.45, variability * 0.35 + (1.0 - energy) * 0.30)
        surprise = min(0.40, brightness * 0.35 + variability * 0.20)
        disgust  = min(0.25, variability * 0.15 + (1.0 - brightness) * 0.10)
        neutral  = max(0.12, 1.0 - (angry + happy + sad + fear + surprise + disgust) * 0.42)

        raw = {
            "neutral": neutral, "happy": happy, "angry": angry,
            "sad": sad, "fear": fear, "surprise": surprise, "disgust": disgust,
        }
        total = sum(raw.values())
        return {k: v / total for k, v in raw.items()}

    # ── Audio byte conversion ─────────────────────────────────────────────

    def _to_float_audio(self, chunk_bytes: bytes) -> np.ndarray:
        """
        The frontend sends Float32Array buffer as base64.
        After base64 decode, bytes are raw 32-bit IEEE floats in [-1, 1].
        Fall back to uint8 normalization if that interpretation fails.
        """
        n_floats = len(chunk_bytes) // 4
        if n_floats > 0:
            try:
                audio = np.frombuffer(chunk_bytes[: n_floats * 4], dtype=np.float32)
                if np.isfinite(audio).all() and -2.0 <= float(audio.min()) and float(audio.max()) <= 2.0:
                    return audio
            except Exception:
                pass

        # Fallback: uint8 → normalize to [-1, 1]
        arr = np.frombuffer(chunk_bytes, dtype=np.uint8).astype(np.float32)
        return (arr / 128.0) - 1.0

    # ── Fallbacks ─────────────────────────────────────────────────────────

    def _fallback(self, chunk_bytes: bytes) -> Dict[str, float]:
        """Ultra-simple byte-statistics fallback when librosa is unavailable."""
        try:
            arr = np.frombuffer(chunk_bytes, dtype=np.uint8).astype(np.float32) / 255.0
            energy = float(np.mean(np.abs(arr - 0.5)) * 2)
            zcr    = float(np.mean(np.diff(np.sign(arr - 0.5)) != 0))

            neutral = max(0.30, 1.0 - energy * 0.70)
            happy   = min(0.40, energy * 0.30 + zcr * 0.20)
            angry   = min(0.30, energy * 0.40 + zcr * 0.30)
            sad     = min(0.20, (1.0 - energy) * 0.40)
            total   = neutral + happy + angry + sad
            return {
                "neutral": neutral / total, "happy": happy / total,
                "angry":   angry   / total, "sad":   sad   / total,
                "fear": 0.0, "surprise": 0.0, "disgust": 0.0,
            }
        except Exception:
            return self._neutral()

    def _neutral(self) -> Dict[str, float]:
        return {
            "neutral": 0.70, "happy": 0.12, "angry": 0.05,
            "sad": 0.08, "fear": 0.02, "surprise": 0.02, "disgust": 0.01,
        }