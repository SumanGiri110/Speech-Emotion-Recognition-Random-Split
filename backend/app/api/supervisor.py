from fastapi import APIRouter, Request, HTTPException, Depends
from app.core.deps import require_role, get_current_user
from app.models.entities import UserRole, User
from typing import Optional, List
import re
import math

router = APIRouter()

from app.services.monitoring_service import compute_employee_monitoring

@router.get("/my-employees", dependencies=[Depends(require_role([UserRole.SUPERVISOR]))])
async def my_employees(request: Request, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return []
    cursor = db.users.find(
        {
            "role": UserRole.EMPLOYEE,
            "supervisor_id": current_user.email,
            "company_id": current_user.company_id,
        }
    )
    employees = []
    async for u in cursor:
        if "_id" in u:
            u["_id"] = str(u["_id"])
            u["id"] = u["_id"]
        employees.append(User(**u))
    return employees

@router.get("/search-employees", dependencies=[Depends(require_role([UserRole.SUPERVISOR]))])
async def search_employees(
    request: Request,
    q: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """
    Search employees within the same company so supervisors can add them to monitoring.
    Returns only employees approved by their tenant admin.
    """
    db = request.app.state.db
    if db is None:
        return []

    query = {
        "role": UserRole.EMPLOYEE,
        "company_id": current_user.company_id,
        "is_approved": True,
        "supervisor_id": {"$ne": current_user.email},
    }

    if q:
        # Basic fuzzy search for email or name.
        safe_q = re.escape(q.strip())
        regex = {"$regex": safe_q, "$options": "i"}
        query["$or"] = [{"email": regex}, {"name": regex}, {"firstName": regex}, {"lastName": regex}]

    cursor = db.users.find(query).limit(25)
    results = []
    async for u in cursor:
        if "_id" in u:
            u["_id"] = str(u["_id"])
            u["id"] = u["_id"]
        results.append(User(**u))
    return results

@router.get("/monitoring/overview", dependencies=[Depends(require_role([UserRole.SUPERVISOR]))])
async def monitoring_overview(
    request: Request,
    points: int = 5,
    history_limit: int = 5,
    current_user: User = Depends(get_current_user),
):
    """
    Tenant-scoped monitoring overview that classifies employees as high-risk /
    high-positive based on the last `points` fused emotion points.
    """
    db = request.app.state.db
    if db is None:
        return {"summary": {}, "employees": []}

    cfg = request.app.state.config

    employees_cursor = db.users.find(
        {"role": UserRole.EMPLOYEE, "supervisor_id": current_user.email, "company_id": current_user.company_id}
    )
    employees: List[User] = []
    async for u in employees_cursor:
        if "_id" in u:
            u["_id"] = str(u["_id"])
            u["id"] = u["_id"]
        employees.append(User(**u))

    computed = []
    high_risk_count = 0
    high_positive_count = 0
    angry_customer_count = 0

    for emp in employees:
        metrics = await compute_employee_monitoring(
            db=db, cfg=cfg, employee_user=emp, points=points, history_limit=history_limit
        )
        if metrics.get("highRisk"):
            high_risk_count += 1
        if metrics.get("highPositive"):
            high_positive_count += 1
        if metrics.get("isCustomerAngry"):
            angry_customer_count += 1
        computed.append(metrics)

    summary = {
        "monitoredCount": len(computed),
        "highRiskCount": high_risk_count,
        "highPositiveCount": high_positive_count,
        "angryCustomerCount": angry_customer_count,
        "points": points,
    }
    return {"summary": summary, "employees": computed}

@router.post("/add-employee/{employee_email}", dependencies=[Depends(require_role([UserRole.SUPERVISOR]))])
async def add_employee(request: Request, employee_email: str, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    
    # Ensure the current user is an approved supervisor
    if current_user.role != UserRole.SUPERVISOR or not current_user.is_approved:
        raise HTTPException(status_code=403, detail="forbidden")

    emp = await db.users.find_one(
        {"email": employee_email, "role": UserRole.EMPLOYEE, "company_id": current_user.company_id}
    )
    if not emp:
        raise HTTPException(status_code=404, detail="employee_not_found")
    
    await db.users.update_one({"email": employee_email}, {"$set": {"supervisor_id": current_user.email}})
    return {"status": "added"}

@router.delete("/remove-employee/{employee_email}", dependencies=[Depends(require_role([UserRole.SUPERVISOR]))])
async def remove_employee(request: Request, employee_email: str, current_user: User = Depends(get_current_user)):
    db = request.app.state.db
    if db is None:
        return {"status": "ok"}
    
    # Ensure the current user is an approved supervisor
    if current_user.role != UserRole.SUPERVISOR or not current_user.is_approved:
        raise HTTPException(status_code=403, detail="forbidden")

    # Ensure the employee is actually assigned to this supervisor
    emp = await db.users.find_one(
        {"email": employee_email, "supervisor_id": current_user.email, "company_id": current_user.company_id}
    )
    if not emp:
        raise HTTPException(status_code=404, detail="employee_not_found_or_not_assigned_to_you")

    await db.users.update_one({"email": employee_email}, {"$set": {"supervisor_id": None}})
    return {"status": "removed"}

