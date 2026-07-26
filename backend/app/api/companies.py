from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any

from app.core.deps import get_current_user
from app.models.entities import User, UserRole
from app.services.user_service import create_or_update_user
from app.services.monitoring_service import compute_employee_monitoring
from bson import ObjectId

router = APIRouter()


def _company_to_response(doc: dict) -> dict:
    if not doc:
        return doc
    if "_id" in doc:
        doc["id"] = str(doc["_id"])
        doc["_id"] = doc["id"]
    return doc


@router.get("/approved")
async def approved_companies(request: Request):
    db = request.app.state.db
    if db is None:
        return []
    cursor = db.companies.find({"status": "approved"})
    return [_company_to_response(c) async for c in cursor]


class CompanyRegisterBody(BaseModel):
    companyName: str
    adminEmail: EmailStr
    adminName: Optional[str] = None


@router.post("/register")
async def register_company(request: Request, body: CompanyRegisterBody):
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    existing_company = await db.companies.find_one({"admin_email": body.adminEmail})
    if existing_company:
        # If the company already exists, just return it (idempotent UX).
        return _company_to_response(existing_company)

    res = await db.companies.insert_one(
        {
            "name": body.companyName,
            "status": "pending",
            "admin_email": body.adminEmail,
        }
    )
    company_id = str(res.inserted_id)

    # Create company admin user in "pending approval" state.
    await create_or_update_user(
        request.app,
        {
            "email": body.adminEmail,
            "name": body.adminName or body.adminEmail,
            "role": UserRole.ADMIN,
            "is_approved": False,
            "company_id": company_id,
        },
    )

    company_doc = await db.companies.find_one({"_id": res.inserted_id})
    return _company_to_response(company_doc)


@router.get("/pending")
async def pending_companies(request: Request, current_user: User = Depends(get_current_user)):
    # Only system admin can approve company registrations.
    if not current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    db = request.app.state.db
    if db is None:
        return []
    cursor = db.companies.find({"status": "pending"})
    return [_company_to_response(c) async for c in cursor]


class BulkCompanyIdsBody(BaseModel):
    companyIds: List[str]


@router.post("/bulk-approve", dependencies=[Depends(get_current_user)])
async def bulk_approve_companies(
    request: Request,
    body: BulkCompanyIdsBody,
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    # Approve companies and their admin accounts.
    for company_id in body.companyIds:
        if not company_id:
            continue
        company_doc = None
        if ObjectId.is_valid(company_id):
            company_doc = await db.companies.find_one({"_id": ObjectId(company_id)})
        if not company_doc:
            company_doc = await db.companies.find_one({"id": company_id})

        if not company_doc:
            continue
        await db.companies.update_one({"_id": company_doc["_id"]}, {"$set": {"status": "approved"}})
        admin_email = company_doc.get("admin_email")
        if admin_email:
            await db.users.update_many(
                {"email": admin_email, "role": UserRole.ADMIN},
                {"$set": {"is_approved": True}},
            )

    return {"status": "ok"}


@router.post("/bulk-reject", dependencies=[Depends(get_current_user)])
async def bulk_reject_companies(
    request: Request,
    body: BulkCompanyIdsBody,
    current_user: User = Depends(get_current_user),
):
    if not current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")
    db = request.app.state.db
    if db is None:
        raise HTTPException(status_code=500, detail="database_not_available")

    for company_id in body.companyIds:
        if not company_id:
            continue
        company_doc = None
        if ObjectId.is_valid(company_id):
            company_doc = await db.companies.find_one({"_id": ObjectId(company_id)})
        if not company_doc:
            company_doc = await db.companies.find_one({"id": company_id})
        if not company_doc:
            continue
        admin_email = company_doc.get("admin_email")
        if admin_email:
            await db.users.delete_many({"email": admin_email, "role": UserRole.ADMIN})
        await db.companies.delete_one({"_id": company_doc["_id"]})

    return {"status": "ok"}


@router.get("/monitoring/overview")
async def company_monitoring_overview(
    request: Request,
    points: int = 5,
    history_limit: int = 5,
    current_user: User = Depends(get_current_user),
):
    """
    Company admin monitoring overview (tenant-scoped).
    Returns monitoring computed for all supervisors and their employees.
    """
    if current_user.role != UserRole.ADMIN or current_user.is_system_admin:
        raise HTTPException(status_code=403, detail="forbidden")

    db = request.app.state.db
    if db is None:
        return {"summary": {}, "supervisors": []}

    cfg = request.app.state.config
    company_id = current_user.company_id

    supervisors_cursor = db.users.find(
        {"role": UserRole.SUPERVISOR, "company_id": company_id, "is_approved": True}
    )
    supervisors: List[User] = []
    async for s in supervisors_cursor:
        if "_id" in s:
            s["_id"] = str(s["_id"])
            s["id"] = s["_id"]
        supervisors.append(User(**s))

    supervisors_payload: List[Dict[str, Any]] = []
    high_risk_total = 0
    high_positive_total = 0
    angry_customer_total = 0
    monitored_total = 0

    for sup in supervisors:
        employees_cursor = db.users.find(
            {
                "role": UserRole.EMPLOYEE,
                "company_id": company_id,
                "supervisor_id": sup.email,
                "is_approved": True,
            }
        )
        employees: List[User] = []
        async for u in employees_cursor:
            if "_id" in u:
                u["_id"] = str(u["_id"])
                u["id"] = u["_id"]
            employees.append(User(**u))

        computed_employees: List[Dict[str, Any]] = []
        hr = 0
        hp = 0
        angry = 0

        for emp in employees:
            metrics = await compute_employee_monitoring(
                db=db,
                cfg=cfg,
                employee_user=emp,
                points=points,
                history_limit=history_limit,
            )
            if metrics.get("highRisk"):
                hr += 1
                high_risk_total += 1
            if metrics.get("highPositive"):
                hp += 1
                high_positive_total += 1
            if metrics.get("isCustomerAngry"):
                angry += 1
                angry_customer_total += 1
            monitored_total += 1
            computed_employees.append(metrics)

        supervisors_payload.append(
            {
                "id": sup.id,
                "email": sup.email,
                "name": sup.name,
                "employeeCount": len(computed_employees),
                "highRiskCount": hr,
                "highPositiveCount": hp,
                "angryCustomerCount": angry,
                "employees": computed_employees,
            }
        )

    summary = {
        "monitoredCount": monitored_total,
        "highRiskCount": high_risk_total,
        "highPositiveCount": high_positive_total,
        "angryCustomerCount": angry_customer_total,
        "points": points,
    }
    return {"summary": summary, "supervisors": supervisors_payload}

