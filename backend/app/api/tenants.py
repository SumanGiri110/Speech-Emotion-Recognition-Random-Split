from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from typing import List, Literal, Optional

from bson import ObjectId

from app.core.deps import get_current_user
from app.models.entities import User, UserRole

router = APIRouter()


class PendingRole(str):
    pass


@router.get("/me/pending")
async def pending_tenants(
    request: Request,
    role: Literal["employee", "supervisor"],
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.ADMIN or current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")

    db = request.app.state.db
    if db is None:
        return []

    cursor = db.users.find(
        {
            "company_id": current_user.company_id,
            "role": role,
            "is_approved": False,
        }
    )
    users = []
    async for u in cursor:
        if "_id" in u:
            u["_id"] = str(u["_id"])
            u["id"] = u["_id"]
        users.append(u)
    return users


class BulkApproveRejectBody(BaseModel):
    role: Literal["employee", "supervisor"]
    emails: List[EmailStr]


@router.post("/me/pending/approve")
async def approve_pending_tenants(
    request: Request,
    body: BulkApproveRejectBody,
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.ADMIN or current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")

    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    await db.users.update_many(
        {
            "company_id": current_user.company_id,
            "role": body.role,
            "email": {"$in": body.emails},
        },
        {"$set": {"is_approved": True}},
    )
    return {"status": "ok"}


@router.post("/me/pending/reject")
async def reject_pending_tenants(
    request: Request,
    body: BulkApproveRejectBody,
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.ADMIN or current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")

    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    await db.users.delete_many(
        {
            "company_id": current_user.company_id,
            "role": body.role,
            "email": {"$in": body.emails},
        }
    )
    return {"status": "ok"}

