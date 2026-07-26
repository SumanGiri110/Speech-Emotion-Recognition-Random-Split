from fastapi import APIRouter, Request, HTTPException, Depends
from bson import ObjectId
from typing import Optional
from datetime import datetime
from app.core.deps import get_current_user
from app.models.entities import User, UserRole

router = APIRouter()

def serialize_doc(doc: dict) -> dict:
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
        doc["id"] = str(doc["_id"])  # Ensure id is string for frontend compatibility
    return doc

@router.get("")
async def list_sessions(request: Request, employeeId: Optional[str] = None, status: Optional[str] = None, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return []
    query = {}
    if status:
        query["status"] = status
    if current_user.role == UserRole.ADMIN:
        if employeeId:
            query["user_id"] = employeeId
        # Company scoping for non-system admins.
        if not current_user.is_system_admin and current_user.company_id:
            query["company_id"] = current_user.company_id
    elif current_user.role == UserRole.SUPERVISOR:
        employees = await db.users.find({"supervisor_id": current_user.email, "company_id": current_user.company_id}).to_list(None)
        # Sessions store the user's Mongo `_id` string (see websocket EmotionService),
        # not the user's email. Map employees to their `_id`.
        query["user_id"] = {"$in": [str(u["_id"]) for u in employees if u.get("_id") is not None]}
        query["company_id"] = current_user.company_id
    else:
        # Employees store their session records under their Mongo `_id` string.
        employee_ids: list[str] = []
        if current_user.id:
            employee_ids.append(current_user.id)
        if current_user.email:
            employee_ids.append(current_user.email)
        if employeeId:
            employee_ids.append(employeeId)
        # Support legacy docs keyed by different user identifier variants.
        deduped_ids = list(dict.fromkeys([v for v in employee_ids if v]))
        query["user_id"] = deduped_ids[0] if len(deduped_ids) == 1 else {"$in": deduped_ids}
        if current_user.company_id:
            query["company_id"] = current_user.company_id
    cursor = db.sessions.find(query)
    sessions = []
    async for s in cursor:
        serialized = serialize_doc(s)
        # Ensure frontend compatibility
        if "employeeId" not in serialized and "user_id" in serialized:
            serialized["employeeId"] = serialized["user_id"]
        if "startTime" not in serialized and "start_time" in serialized:
            serialized["startTime"] = serialized["start_time"]
        if "endTime" not in serialized and "end_time" in serialized:
            serialized["endTime"] = serialized["end_time"]
        sessions.append(serialized)
    return sessions

@router.post("")
async def create_session(request: Request, payload: dict, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")
    
    employee_id = payload.get("employeeId") or current_user.id or current_user.email
    company_id = current_user.company_id
    status = payload.get("status", "active")
    
    # Prevent duplicate "active" sessions for the same employee.
    if status == "active":
        existing = await db.sessions.find_one(
            {"user_id": employee_id, "company_id": company_id, "end_time": None, "status": "active"}
        )
        if existing:
            serialized = serialize_doc(existing)
            if "startTime" not in serialized and "start_time" in serialized:
                serialized["startTime"] = serialized["start_time"]
            if "endTime" not in serialized and "end_time" in serialized:
                serialized["endTime"] = serialized["end_time"]
            serialized["employeeId"] = serialized.get("employeeId") or serialized.get("user_id")
            return serialized

    doc = {
        "user_id": employee_id,
        "employeeId": employee_id,
        "company_id": company_id,
        "start_time": datetime.utcnow(),
        "end_time": None,
        "status": status,
    }
    res = await db.sessions.insert_one(doc)
    created = await db.sessions.find_one({"_id": res.inserted_id})
    serialized = serialize_doc(created)
    
    # Camelcase mapping for frontend
    if "startTime" not in serialized and "start_time" in serialized:
        serialized["startTime"] = serialized["start_time"]
    if "endTime" not in serialized and "end_time" in serialized:
        serialized["endTime"] = serialized["end_time"]
    
    return serialized   # ← single object, NOT a list

@router.put("/{id}")
async def update_session(request: Request, id: str, payload: dict, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")
    allowed = {}
    # Handle both frontend and backend field names
    field_mapping = {
        "endTime": "end_time",
        "startTime": "start_time", 
        "status": "status"
    }
    for frontend_field, backend_field in field_mapping.items():
        if frontend_field in payload:
            allowed[backend_field] = payload[frontend_field]
        elif backend_field in payload:
            allowed[backend_field] = payload[backend_field]
    if not allowed:
        raise HTTPException(status_code=400, detail="no_allowed_fields")
    filter_doc = {"_id": ObjectId(id)} if ObjectId.is_valid(id) else {"id": id}
    res = await db.sessions.update_one(filter_doc, {"$set": allowed})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="not_found")
    doc = await db.sessions.find_one(filter_doc)
    serialized = serialize_doc(doc)
    # Ensure frontend compatibility
    if "employeeId" not in serialized and "user_id" in serialized:
        serialized["employeeId"] = serialized["user_id"]
    if "startTime" not in serialized and "start_time" in serialized:
        serialized["startTime"] = serialized["start_time"]
    if "endTime" not in serialized and "end_time" in serialized:
        serialized["endTime"] = serialized["end_time"]
    return serialized