from fastapi import APIRouter, Request, Depends
from app.core.deps import require_role, get_current_user
from app.models.entities import User

router = APIRouter()

@router.get("/me")
async def me(request: Request, current_user: User = Depends(get_current_user)):
    return current_user

@router.delete("/delete", dependencies=[Depends(require_role("employee"))])
async def delete_account(request: Request, user: dict = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    email = user["email"]
    await db.alerts.delete_many({"user_id": email})
    await db.sessions.delete_many({"user_id": email})
    await db.users.delete_one({"email": email})
    await db.users.update_many({"supervisor_id": email}, {"$set": {"supervisor_id": None}})
    return {"status": "deleted"}
