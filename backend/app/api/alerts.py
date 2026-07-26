from fastapi import APIRouter, Request, Depends, HTTPException
from app.core.deps import get_current_user
from app.models.entities import User, UserRole
from bson import ObjectId

router = APIRouter()

@router.get("")
async def list_alerts(
    request: Request,
    current_user: User = Depends(get_current_user),
    # Frontend historically sends `employeeId` (not `user_id`), so accept both.
    employeeId: str | None = None,
    user_id: str | None = None,
    resolved: bool | None = None,
    level: str | None = None,
):
    db = request.app.state.db
    if db is None:
        return []

    # Prefer explicit user_id if provided, otherwise accept employeeId as alias.
    resolved_user_id = user_id or employeeId

    if current_user.role == UserRole.ADMIN:
        query = {"user_id": resolved_user_id} if resolved_user_id else {}
        if not current_user.is_system_admin and current_user.company_id:
            query["company_id"] = current_user.company_id
    elif current_user.role == UserRole.SUPERVISOR:
        employees = await db.users.find({"supervisor_id": current_user.email, "company_id": current_user.company_id}).to_list(None)
        # Alerts are stored under the employee Mongo `_id` string (consistent with websocket pipeline).
        query = {"user_id": {"$in": [str(u["_id"]) for u in employees if u.get("_id") is not None]}}
        query["company_id"] = current_user.company_id
    else:
        query = {"user_id": current_user.id or current_user.email}
        if current_user.company_id:
            query["company_id"] = current_user.company_id

    if resolved is not None:
        query["resolved"] = resolved
    if level:
        query["type"] = level
    cursor = db.alerts.find(query)
    alerts = []
    async for a in cursor:
        uid = a.get("user_id")
        user_doc = None
        if uid:
            if ObjectId.is_valid(uid):
                user_doc = await db.users.find_one({"_id": ObjectId(uid)})
            if user_doc is None:
                user_doc = await db.users.find_one({"email": uid})
        if user_doc:
            a["employee_name"] = user_doc.get("name") or user_doc.get("email")
            a["employee_email"] = user_doc.get("email")
        a["_id"] = str(a["_id"])
        alerts.append(a)
    return alerts

@router.post("")
async def create_alert(request: Request, body: dict, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")
    doc = {
        "user_id": body.get("employeeId") or current_user.id or current_user.email,
        "company_id": current_user.company_id,
        "type": body.get("type", "info"),
        "message": body.get("message", ""),
        "timestamp": body.get("timestamp"),
        "resolved": False,
    }
    res = await db.alerts.insert_one(doc)
    created = await db.alerts.find_one({"_id": res.inserted_id})
    created["_id"] = str(created["_id"])
    return created

@router.patch("/{id}/resolve")
async def resolve_alert(request: Request, id: str, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")
    filter_doc = {"_id": ObjectId(id)} if ObjectId.is_valid(id) else {"id": id}
    res = await db.alerts.update_one(filter_doc, {"$set": {"resolved": True}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="not_found")
    doc = await db.alerts.find_one(filter_doc)
    doc["_id"] = str(doc["_id"])
    return doc


@router.put("/{id}/resolve")
async def resolve_alert_put(request: Request, id: str, current_user: User = Depends(get_current_user)):
    return await resolve_alert(request, id, current_user)