from fastapi import APIRouter, Request, HTTPException, Depends
from bson import ObjectId
from typing import Optional
from app.core.deps import get_current_user
from app.models.entities import User, UserRole
from app.services.user_service import serialize_user

router = APIRouter()

def serialize_profile(doc: dict) -> dict:
    """Ensure id is always present as a string."""
    if doc and "_id" in doc:
        doc["id"] = str(doc["_id"])
        doc["_id"] = doc["id"]
    return doc

@router.get("/me")
async def my_profile(request: Request, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        # Fall back to returning current_user with id set
        data = current_user.model_dump()
        data["id"] = current_user.id or current_user.email
        return data
    # Re-fetch from DB so we get the raw doc with _id
    doc = await db.users.find_one({"email": current_user.email})
    if not doc:
        raise HTTPException(status_code=404, detail="not_found")
    # Add computed system admin flag (not stored in DB).
    doc["is_system_admin"] = getattr(current_user, "is_system_admin", False)
    return serialize_profile(serialize_user(doc))

@router.get("")
async def list_profiles(
    request: Request,
    role: Optional[str] = None,
    supervisorId: Optional[str] = None,
    status: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    db = request.app.state.db
    if db is None:
        return []
    query = {}
    if role:
        query["role"] = role
    if supervisorId:
        query["supervisor_id"] = supervisorId
    if status:
        if status == "approved":
            query["is_approved"] = True
        elif status == "pending":
            query["is_approved"] = False
    if current_user.role == UserRole.SUPERVISOR:
        query["supervisor_id"] = current_user.email
    elif current_user.role == UserRole.EMPLOYEE:
        query["email"] = current_user.email
    elif current_user.role == UserRole.ADMIN and not current_user.is_system_admin:
        # Company admins should only see users within their company.
        query["company_id"] = current_user.company_id
    if current_user.role == UserRole.SUPERVISOR:
        query["company_id"] = current_user.company_id
    if current_user.role == UserRole.EMPLOYEE:
        query["company_id"] = current_user.company_id
    cursor = db.users.find(query)
    return [serialize_profile(serialize_user(u)) async for u in cursor]

@router.get("/{id}")
async def get_profile(
    request: Request,
    id: str,
    current_user: User = Depends(get_current_user)
):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=404, detail="not_found")
    doc = None
    if ObjectId.is_valid(id):
        doc = await db.users.find_one({"_id": ObjectId(id)})
    if not doc:
        doc = await db.users.find_one({"email": id})
    if not doc:
        raise HTTPException(status_code=404, detail="not_found")
    if current_user.role == UserRole.SUPERVISOR and doc.get("supervisor_id") != current_user.email:
        raise HTTPException(status_code=403, detail="forbidden")
    if current_user.role == UserRole.EMPLOYEE and doc.get("email") != current_user.email:
        raise HTTPException(status_code=403, detail="forbidden")
    if current_user.role == UserRole.ADMIN and not current_user.is_system_admin:
        if doc.get("company_id") != current_user.company_id:
            raise HTTPException(status_code=403, detail="forbidden")
    return serialize_profile(serialize_user(doc))

@router.put("/{id}")
async def update_profile(
    request: Request,
    id: str,
    payload: dict,
    current_user: User = Depends(get_current_user)
):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    allowed_updates = {}

    # Fields any user can update on their own profile
    user_fields = ["name", "isOnline", "cameraEnabled", "micEnabled",
                   "status", "currentEmotion", "riskLevel"]
    for k in user_fields:
        if k in payload:
            allowed_updates[k] = payload[k]

    # Admin-only fields
    if current_user.role == UserRole.ADMIN:
        for k in ["role", "is_approved", "supervisor_id"]:
            if k in payload:
                allowed_updates[k] = payload[k]

    if not allowed_updates:
        raise HTTPException(status_code=400, detail="no_allowed_fields")

    filter_doc = {"_id": ObjectId(id)} if ObjectId.is_valid(id) else {"email": id}
    res = await db.users.update_one(filter_doc, {"$set": allowed_updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="not_found")
    doc = await db.users.find_one(filter_doc)
    return serialize_profile(serialize_user(doc))