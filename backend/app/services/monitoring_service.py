from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import math


NEGATIVE_LABELS = ["angry", "sad", "fear", "disgust"]
POSITIVE_LABELS = ["happy", "surprise"]


def _safe_fused(fused: Any) -> Dict[str, float]:
    if not fused or not isinstance(fused, dict):
        return {}
    return fused


def _neg_score(fused: Dict[str, float]) -> float:
    return sum(float(fused.get(k, 0.0) or 0.0) for k in NEGATIVE_LABELS)


def _pos_score(fused: Dict[str, float]) -> float:
    return sum(float(fused.get(k, 0.0) or 0.0) for k in POSITIVE_LABELS)


def _dominant(fused: Dict[str, float]) -> Tuple[str, float]:
    if not fused:
        return ("neutral", 0.0)
    dominant = max(fused.items(), key=lambda kv: float(kv[1] or 0.0))
    return (str(dominant[0]).capitalize(), float(dominant[1] or 0.0))


def _serialize_session(doc: Dict[str, Any]) -> Dict[str, Any]:
    if not doc:
        return doc
    if "_id" in doc:
        doc["_id"] = str(doc["_id"])
        doc["id"] = str(doc["_id"])
    if "start_time" in doc and "startTime" not in doc:
        doc["startTime"] = doc.get("start_time")
    if "end_time" in doc and "endTime" not in doc:
        doc["endTime"] = doc.get("end_time")
    return doc


async def compute_employee_monitoring(
    *,
    db: Any,
    cfg: Any,
    employee_user: Any,
    points: int,
    history_limit: int,
) -> Dict[str, Any]:
    """
    Compute high-risk / high-positive flags from the last `points` fused emotion
    entries in the most recent session timeline.
    """
    company_id = getattr(employee_user, "company_id", None)
    employee_id = getattr(employee_user, "id", None) or getattr(employee_user, "email", None)

    session_doc = await db.sessions.find_one(
        {
            "user_id": employee_id,
            "company_id": company_id,
            "status": {"$in": ["active", "completed"]},
        },
        sort=[("_id", -1)],
    )
    timeline: List[Dict[str, Any]] = []
    if session_doc:
        timeline = session_doc.get("timeline") or []

    points = max(int(points or 0), 1)
    tail = timeline[-points:] if timeline else []

    neg_threshold = float(getattr(cfg.thresholds, "negative_emotion_threshold", 0.6))
    pos_threshold = float(getattr(cfg.thresholds, "moderate_stress_threshold", 0.5))
    consecutive_required = int(math.ceil(points * 0.6))

    negative_hits = 0
    positive_hits = 0
    neg_scores: List[float] = []
    pos_scores: List[float] = []
    latest_emotion = "Neutral"
    latest_confidence = 0.0

    for pt in tail:
        fused = _safe_fused(pt.get("fused"))
        neg = _neg_score(fused)
        pos = _pos_score(fused)
        neg_scores.append(neg)
        pos_scores.append(pos)

        if neg >= neg_threshold:
            negative_hits += 1
        if pos >= pos_threshold:
            positive_hits += 1

    if tail:
        latest_fused = _safe_fused(tail[-1].get("fused"))
        latest_emotion, latest_confidence = _dominant(latest_fused)

    high_risk = negative_hits >= consecutive_required
    high_positive = positive_hits >= consecutive_required

    # Marks on the single latest reading (no consecutive-hit smoothing) so a
    # currently-angry customer shows up immediately rather than waiting for
    # the sustained high_risk classification above.
    min_confidence = float(getattr(cfg.thresholds, "min_display_confidence", 0.4))
    is_customer_angry = latest_emotion == "Angry" and latest_confidence >= min_confidence

    # Session history for expand/click views
    history_cursor = db.sessions.find(
        {"user_id": employee_id, "company_id": company_id},
        projection=None,
    ).sort([("_id", -1)]).limit(history_limit)

    session_history: List[Dict[str, Any]] = []
    async for s in history_cursor:
        session_history.append(_serialize_session(dict(s)))

    return {
        "id": employee_user.id,
        "email": employee_user.email,
        "name": employee_user.name,
        "isOnline": employee_user.isOnline,
        "company_id": company_id,
        "highRisk": high_risk,
        "highPositive": high_positive,
        "isCustomerAngry": is_customer_angry,
        "riskLevel": "high" if high_risk else "low",
        "latestEmotion": latest_emotion,
        "latestConfidence": latest_confidence,
        "negativeHits": negative_hits,
        "positiveHits": positive_hits,
        "averageNegativeScore": round(sum(neg_scores) / len(neg_scores), 4) if neg_scores else 0.0,
        "averagePositiveScore": round(sum(pos_scores) / len(pos_scores), 4) if pos_scores else 0.0,
        "sessionHistory": session_history,
    }

