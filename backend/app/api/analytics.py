from fastapi import APIRouter, Request, HTTPException, Depends, Query
from app.core.deps import get_current_user
from app.models.entities import User, UserRole
from datetime import datetime, timedelta
from typing import Optional, List
from bson import ObjectId
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/session/{session_id}")
async def session_analytics(request: Request, session_id: str, user: dict = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return {}
    
    try:
        doc = await db.sessions.find_one({"_id": ObjectId(session_id)})
        if not doc:
            raise HTTPException(status_code=404, detail="not_found")
            
        # Check permissions based on role
        role = user.get("role")
        if role == "admin":
            return await _enhance_session_data(doc)
        if role == "supervisor":
            owner = await db.users.find_one({"_id": doc.get("user_id")})
            if owner and owner.get("supervisor_id") == user["email"]:
                return await _enhance_session_data(doc)
            raise HTTPException(status_code=403, detail="forbidden")
        if role == "employee":
            if str(doc.get("user_id")) == user.get("id"):
                return await _enhance_session_data(doc)
            raise HTTPException(status_code=403, detail="forbidden")
        raise HTTPException(status_code=403, detail="forbidden")
    except Exception as e:
        logger.error(f"Error in session analytics: {e}")
        raise HTTPException(status_code=500, detail="internal_error")

@router.get("/employee/{email}")
async def employee_analytics(request: Request, email: str, user: dict = Depends(get_current_user), 
                          days: int = Query(7, ge=1, le=90)):
    db = request.app.state.db
    if db is None:
        return {}
    
    try:
        # Determine target user based on role
        role = user.get("role")
        if role == "admin":
            target_user = await db.users.find_one({"email": email})
        elif role == "supervisor":
            target_user = await db.users.find_one({"email": email, "supervisor_id": user["email"]})
            if not target_user:
                raise HTTPException(status_code=403, detail="forbidden")
        else:
            if email != user["email"]:
                raise HTTPException(status_code=403, detail="forbidden")
            target_user = await db.users.find_one({"email": email})
        
        if not target_user:
            raise HTTPException(status_code=404, detail="user_not_found")
            
        target_id = str(target_user["_id"])
        
        # Calculate date range
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days)
        
        # Get sessions in date range
        sessions = await db.sessions.find({
            "user_id": target_id,
            "started_at": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
        }).to_list(None)
        
        # Get alerts in date range
        alerts = await db.alerts.find({
            "user_id": target_id,
            "timestamp": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
        }).to_list(None)
        
        # Calculate analytics
        analytics = await _calculate_employee_analytics(sessions, alerts, start_date, end_date)
        
        return {
            "user_email": email,
            "period_days": days,
            "summary": analytics
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in employee analytics: {e}")
        raise HTTPException(status_code=500, detail="internal_error")

@router.get("/dashboard/overview")
async def dashboard_overview(request: Request, user: dict = Depends(get_current_user),
                         days: int = Query(7, ge=1, le=90)):
    """Get overview analytics for dashboards"""
    db = request.app.state.db
    if db is None:
        return {}
    
    try:
        role = user.get("role")
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days)
        
        if role == "admin":
            return await _get_admin_overview(db, start_date, end_date)
        elif role == "supervisor":
            return await _get_supervisor_overview(db, user["email"], start_date, end_date)
        elif role == "employee":
            return await _get_employee_overview(db, user.get("id"), start_date, end_date)
        else:
            raise HTTPException(status_code=403, detail="forbidden")
            
    except Exception as e:
        logger.error(f"Error in dashboard overview: {e}")
        raise HTTPException(status_code=500, detail="internal_error")

@router.get("/trends/emotions")
async def emotion_trends(request: Request, user: dict = Depends(get_current_user),
                       days: int = Query(30, ge=1, le=365)):
    """Get emotion trends over time"""
    db = request.app.state.db
    if db is None:
        return {}
    
    try:
        role = user.get("role")
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days)
        
        if role == "admin":
            # All users
            pipeline = _get_emotion_trends_pipeline(start_date, end_date)
        elif role == "supervisor":
            # Only supervised employees
            employees = await db.users.find({"supervisor_id": user["email"]}).to_list(None)
            employee_ids = [str(emp["_id"]) for emp in employees]
            pipeline = _get_emotion_trends_pipeline(start_date, end_date, employee_ids)
        elif role == "employee":
            # Only self
            pipeline = _get_emotion_trends_pipeline(start_date, end_date, [user.get("id")])
        else:
            raise HTTPException(status_code=403, detail="forbidden")
            
        trends = await db.sessions.aggregate(pipeline).to_list(None)
        return {"trends": trends}
        
    except Exception as e:
        logger.error(f"Error in emotion trends: {e}")
        raise HTTPException(status_code=500, detail="internal_error")

# Helper functions
async def _enhance_session_data(session_doc: dict) -> dict:
    """Enhance session data with additional analytics"""
    session_doc["_id"] = str(session_doc["_id"])
    
    # Calculate session duration
    if session_doc.get("ended_at"):
        duration = session_doc["ended_at"] - session_doc["started_at"]
        session_doc["duration_minutes"] = round(duration / 60, 2)
    
    # Analyze emotion timeline
    timeline = session_doc.get("timeline", [])
    if timeline:
        emotions_over_time = []
        for point in timeline:
            if point.get("fused"):
                dominant_emotion = max(point["fused"].items(), key=lambda x: x[1])
                emotions_over_time.append({
                    "timestamp": point["t"],
                    "dominant_emotion": dominant_emotion[0],
                    "confidence": dominant_emotion[1]
                })
        session_doc["emotions_over_time"] = emotions_over_time
    
    return session_doc

async def _calculate_employee_analytics(sessions: List[dict], alerts: List[dict], 
                                     start_date: datetime, end_date: datetime) -> dict:
    """Calculate comprehensive employee analytics"""
    total_sessions = len(sessions)
    total_alerts = len(alerts)
    
    # Calculate total session time
    total_duration = 0
    active_sessions = 0
    
    for session in sessions:
        if session.get("ended_at"):
            duration = session["ended_at"] - session["started_at"]
            total_duration += duration
        else:
            active_sessions += 1
    
    # Alert breakdown by severity
    alert_severity = {}
    for alert in alerts:
        severity = alert.get("level", "unknown")
        alert_severity[severity] = alert_severity.get(severity, 0) + 1
    
    # Emotion analysis from timeline
    emotion_counts = {}
    total_emotion_points = 0
    
    for session in sessions:
        timeline = session.get("timeline", [])
        for point in timeline:
            if point.get("fused"):
                dominant = max(point["fused"].items(), key=lambda x: x[1])
                emotion = dominant[0]
                emotion_counts[emotion] = emotion_counts.get(emotion, 0) + 1
                total_emotion_points += 1
    
    return {
        "total_sessions": total_sessions,
        "active_sessions": active_sessions,
        "total_duration_hours": round(total_duration / 3600, 2),
        "average_session_minutes": round(total_duration / max(total_sessions, 1) / 60, 2) if total_sessions > 0 else 0,
        "total_alerts": total_alerts,
        "alert_breakdown": alert_severity,
        "emotion_distribution": {k: round(v / max(total_emotion_points, 1) * 100, 1) for k, v in emotion_counts.items()},
        "alerts_per_session": round(total_alerts / max(total_sessions, 1), 2) if total_sessions > 0 else 0
    }

async def _get_admin_overview(db: any, start_date: datetime, end_date: datetime) -> dict:
    """Get admin dashboard overview"""
    total_users = await db.users.count_documents({})
    total_sessions = await db.sessions.count_documents({
        "started_at": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    })
    total_alerts = await db.alerts.count_documents({
        "timestamp": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    })
    
    # User breakdown by role
    role_counts = {}
    async for user in db.users.find({}):
        role = user.get("role", "unknown")
        role_counts[role] = role_counts.get(role, 0) + 1
    
    return {
        "total_users": total_users,
        "total_sessions": total_sessions,
        "total_alerts": total_alerts,
        "user_roles": role_counts,
        "period_days": (end_date - start_date).days
    }

async def _get_supervisor_overview(db: any, supervisor_email: str, start_date: datetime, end_date: datetime) -> dict:
    """Get supervisor dashboard overview"""
    employees = await db.users.find({"supervisor_id": supervisor_email}).to_list(None)
    employee_ids = [str(emp["_id"]) for emp in employees]
    
    total_sessions = await db.sessions.count_documents({
        "user_id": {"$in": employee_ids},
        "started_at": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    })
    
    total_alerts = await db.alerts.count_documents({
        "user_id": {"$in": employee_ids},
        "timestamp": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    })
    
    return {
        "total_employees": len(employees),
        "total_sessions": total_sessions,
        "total_alerts": total_alerts,
        "period_days": (end_date - start_date).days
    }

async def _get_employee_overview(db: any, user_id: str, start_date: datetime, end_date: datetime) -> dict:
    """Get employee dashboard overview"""
    sessions = await db.sessions.find({
        "user_id": user_id,
        "started_at": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    }).to_list(None)
    
    alerts = await db.alerts.find({
        "user_id": user_id,
        "timestamp": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    }).to_list(None)
    
    return {
        "total_sessions": len(sessions),
        "total_alerts": len(alerts),
        "period_days": (end_date - start_date).days
    }

def _get_emotion_trends_pipeline(start_date: datetime, end_date: datetime, user_ids: Optional[List[str]] = None):
    """Get aggregation pipeline for emotion trends"""
    match_stage = {
        "started_at": {"$gte": start_date.timestamp(), "$lte": end_date.timestamp()}
    }
    
    if user_ids:
        match_stage["user_id"] = {"$in": user_ids}
    
    return [
        {"$match": match_stage},
        {"$unwind": "$timeline"},
        {"$match": {"timeline.fused": {"$exists": True}}},
        {
            "$project": {
                "date": {
                    "$dateToString": {
                        "format": "%Y-%m-%d",
                        "date": {"$toDate": {"$multiply": ["$timeline.t", 1000]}}
                    }
                },
                "emotions": "$timeline.fused"
            }
        },
        {
            "$group": {
                "_id": "$date",
                "emotion_averages": {"$avg": "$emotions"}
            }
        },
        {"$sort": {"_id": 1}}
    ]
