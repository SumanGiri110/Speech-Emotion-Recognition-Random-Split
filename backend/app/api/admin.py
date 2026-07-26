from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from app.core.deps import require_role
from app.models.entities import UserRole, User

router = APIRouter()

@router.get("/pending-supervisors", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def pending_supervisors(request: Request):
    db = request.app.state.db
    if db is None:
        return []
    cursor = db.users.find({"role": UserRole.SUPERVISOR, "is_approved": False})
    return [User(**u) async for u in cursor]

@router.post("/approve/{email}", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def approve_supervisor(request: Request, email: str):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    res = await db.users.update_one({"email": email, "role": UserRole.SUPERVISOR}, {"$set": {"is_approved": True}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="not_found")
    return {"status": "approved"}

@router.post("/reject/{email}", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def reject_supervisor(request: Request, email: str):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    await db.users.delete_one({"email": email, "role": UserRole.SUPERVISOR})
    return {"status": "rejected"}

class AssignBody(BaseModel):
    supervisor_email: EmailStr
    employee_email: EmailStr

@router.post("/assign-employee", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def assign_employee(request: Request, body: AssignBody):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    sup = await db.users.find_one({"email": body.supervisor_email, "role": UserRole.SUPERVISOR, "is_approved": True})
    emp = await db.users.find_one({"email": body.employee_email, "role": UserRole.EMPLOYEE})
    if not sup or not emp:
        raise HTTPException(status_code=404, detail="not_found")
    await db.users.update_one({"email": body.employee_email}, {"$set": {"supervisor_id": body.supervisor_email}})
    return {"status": "assigned"}

class UnassignBody(BaseModel):
    employee_email: EmailStr

@router.delete("/unassign-employee", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def unassign_employee(request: Request, body: UnassignBody):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    await db.users.update_one({"email": body.employee_email}, {"$set": {"supervisor_id": None}})
    return {"status": "unassigned"}

class TransferAdminBody(BaseModel):
    new_admin_email: EmailStr

@router.post("/transfer-admin", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def transfer_admin(request: Request, body: TransferAdminBody):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    
    # Find the current admin (the user making the request)
    current_admin_email = request.state.user.email # Assuming current_user is set by dependency
    
    # Demote current admin to employee
    await db.users.update_one({"email": current_admin_email}, {"$set": {"role": UserRole.EMPLOYEE}})
    
    # Promote new user to admin
    res = await db.users.update_one({"email": body.new_admin_email}, {"$set": {"role": UserRole.ADMIN, "is_approved": True}})
    if res.matched_count == 0:
        # If new admin not found, revert current admin's role (optional, but good for consistency)
        await db.users.update_one({"email": current_admin_email}, {"$set": {"role": UserRole.ADMIN}})
        raise HTTPException(status_code=404, detail="new_admin_not_found")

    return {"status": "transferred", "old_admin": current_admin_email, "new_admin": body.new_admin_email}

@router.delete("/delete-user/{email}", dependencies=[Depends(require_role([UserRole.ADMIN]))])
async def delete_user(request: Request, email: EmailStr):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    user_to_delete = await db.users.find_one({"email": email})
    if not user_to_delete:
        raise HTTPException(status_code=404, detail="user_not_found")

    # Perform cascading cleanup
    # 1. If the user was a supervisor, unassign their employees
    if user_to_delete.get("role") == UserRole.SUPERVISOR:
        await db.users.update_many({"supervisor_id": email}, {"$set": {"supervisor_id": None}})
    
    # 2. Delete user's alerts
    await db.alerts.delete_many({"user_id": str(user_to_delete["_id"])}) # Assuming user_id in alerts is ObjectId string
    
    # 3. Delete user's session analytics
    await db.session_analytics.delete_many({"user_id": str(user_to_delete["_id"])}) # Assuming user_id in analytics is ObjectId string

    # 4. Delete the user
    await db.users.delete_one({"email": email})

    return {"status": "user_deleted", "email": email}
