from fastapi import FastAPI
from bson import ObjectId


async def ensure_default_company_and_migrate(app: FastAPI) -> None:
    """
    Best-effort migration for legacy data into a single DefaultCompany tenant.
    This keeps the app working when existing users/sessions/alerts are missing `company_id`.
    """
    db = app.state.db
    if db is None:
        return

    cfg = app.state.config
    admin_default_email = cfg.secrets.admin_default_email

    default_company = await db.companies.find_one({"name": "DefaultCompany"})
    if default_company and default_company.get("_id"):
        default_company_id = str(default_company["_id"])
    else:
        # Create default company so legacy users have a tenant to scope against.
        res = await db.companies.insert_one(
            {
                "name": "DefaultCompany",
                "status": "approved",
                "admin_email": admin_default_email,
            }
        )
        default_company_id = str(res.inserted_id)

    # 1) Users missing company_id -> DefaultCompany (except system admin).
    await db.users.update_many(
        {
            "email": {"$ne": admin_default_email},
            "$or": [{"company_id": {"$exists": False}}, {"company_id": None}],
        },
        {"$set": {"company_id": default_company_id}},
    )

    # 2) Sessions missing company_id -> derive from `user_id` reference.
    async for s in db.sessions.find({"$or": [{"company_id": {"$exists": False}}, {"company_id": None}]}):
        user_ref = s.get("user_id")
        company_id = None
        if user_ref:
            if ObjectId.is_valid(user_ref):
                user_doc = await db.users.find_one({"_id": ObjectId(user_ref)})
            else:
                user_doc = await db.users.find_one({"email": user_ref})
            company_id = user_doc.get("company_id") if user_doc else None

        await db.sessions.update_one(
            {"_id": s["_id"]},
            {"$set": {"company_id": company_id or default_company_id}},
        )

    # 3) Alerts missing company_id -> derive from `user_id` reference.
    async for a in db.alerts.find({"$or": [{"company_id": {"$exists": False}}, {"company_id": None}]}):
        user_ref = a.get("user_id")
        company_id = None
        if user_ref:
            if ObjectId.is_valid(user_ref):
                user_doc = await db.users.find_one({"_id": ObjectId(user_ref)})
            else:
                user_doc = await db.users.find_one({"email": user_ref})
            company_id = user_doc.get("company_id") if user_doc else None

        await db.alerts.update_one(
            {"_id": a["_id"]},
            {"$set": {"company_id": company_id or default_company_id}},
        )

