from typing import Optional, Dict, List
from fastapi import FastAPI
from app.ml.audio_service import AudioEmotionModel
from app.ml.video_service import VideoEmotionModel
from app.ml.fusion_service import fuse
from app.models.entities import Alert, EmotionPoint, SessionAnalytics
from datetime import datetime
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

class EmotionService:
    def __init__(self, app: FastAPI):
        self.app = app
        self.config = app.state.config
        self.audio_model = AudioEmotionModel(self.config.model.audio_onnx_path)
        self.video_model = VideoEmotionModel(self.config.model.video_onnx_path)
        self.db = app.state.db
        self.user_emotion_history: Dict[str, List[Dict]] = {}
        self.last_alert_time: Dict[str, datetime] = {}

    async def process(
        self,
        user_id: str,
        company_id: str | None,
        video_bytes: Optional[bytes],
        audio_bytes: Optional[bytes],
    ) -> Dict[str, Dict[str, float]]:

        current_timestamp = datetime.utcnow().timestamp()
        video_emotion = None
        audio_emotion = None

        if self.config.features.enable_video_emotion and video_bytes:
            video_emotion = await self.video_model.infer(video_bytes)

        if self.config.features.enable_audio_emotion and audio_bytes:
            audio_emotion = await self.audio_model.infer(audio_bytes)

        fused_emotion = fuse(video_emotion, audio_emotion, self.config.model.fusion_strategy)

        # Find active session — use end_time (not ended_at)
        db = self.app.state.db
        session_query = {"user_id": user_id, "end_time": None, "status": "active"}
        if company_id is not None:
            session_query["company_id"] = company_id
        session = await db.sessions.find_one(session_query, sort=[("_id", -1)])

        emotion_point = EmotionPoint(
            t=current_timestamp,
            video=video_emotion,
            audio=audio_emotion,
            fused=fused_emotion,
        )

        if session:
            session_id = str(session["_id"])
            await db.sessions.update_one(
                {"_id": session["_id"]},
                {"$push": {"timeline": emotion_point.dict()}},
            )
        else:
            # No active session — just log, don't create a new one
            session_id = "no_session"
            logger.warning(f"No active session found for user {user_id}")

        if self.config.features.enable_alerts and fused_emotion:
            await self._detect_and_create_alerts(user_id, company_id, session_id, fused_emotion, current_timestamp)

        return {
            "video": video_emotion or {},
            "audio": audio_emotion or {},
            "fused": fused_emotion,
        }

    async def _detect_and_create_alerts(
        self,
        user_id: str,
        company_id: str | None,
        session_id: str,
        fused_emotion: Dict[str, float],
        timestamp: float,
    ):
        try:
            negative_emotions = ["angry", "sad", "fear", "disgust"]
            negative_score = sum(fused_emotion.get(e, 0.0) for e in negative_emotions)

            if user_id not in self.user_emotion_history:
                self.user_emotion_history[user_id] = []

            self.user_emotion_history[user_id].append({
                "timestamp": timestamp,
                "negative_score": negative_score,
                "emotions": fused_emotion.copy(),
            })

            cutoff = timestamp - 600  # 10 minutes
            self.user_emotion_history[user_id] = [
                e for e in self.user_emotion_history[user_id] if e["timestamp"] > cutoff
            ]

            recent_negative = sum(
                1 for e in self.user_emotion_history[user_id][
                    -self.config.thresholds.consecutive_negative_threshold:
                ]
                if e["negative_score"] > self.config.thresholds.negative_emotion_threshold
            )

            severity = self._determine_alert_severity(negative_score, recent_negative)
            if not severity:
                return

            current_time = datetime.utcnow()
            last_alert = self.last_alert_time.get(user_id)
            cooldown = self.config.thresholds.alert_cooldown_seconds

            if last_alert and (current_time - last_alert).total_seconds() < cooldown:
                return

            alert = Alert(
                id=str(ObjectId()),
                user_id=user_id,
                session_id=session_id,
                company_id=company_id,
                level=severity,
                emotion=self._get_dominant_negative_emotion(fused_emotion),
                score=negative_score,
                timestamp=timestamp,
            )
            await self.db.alerts.insert_one(alert.dict(by_alias=True))
            self.last_alert_time[user_id] = current_time
            logger.info(f"Alert [{severity}] for user {user_id}, score={negative_score:.3f}")

        except Exception as e:
            logger.error(f"Alert detection error: {e}")

    def _determine_alert_severity(self, negative_score: float, consecutive_count: int) -> Optional[str]:
        if not self.config.alerts.enable_severity_levels:
            return "warning" if negative_score > self.config.thresholds.negative_emotion_threshold else None
        if (negative_score > self.config.alerts.critical_threshold
                or consecutive_count >= self.config.thresholds.consecutive_negative_threshold):
            return "critical"
        if negative_score > self.config.alerts.warning_threshold:
            return "warning"
        if negative_score > self.config.thresholds.negative_emotion_threshold:
            return "info"
        return None

    def _get_dominant_negative_emotion(self, emotions: Dict[str, float]) -> str:
        negative = ["angry", "sad", "fear", "disgust"]
        return max(
            (e for e in negative if e in emotions),
            key=lambda e: emotions.get(e, 0),
            default="neutral",
        )