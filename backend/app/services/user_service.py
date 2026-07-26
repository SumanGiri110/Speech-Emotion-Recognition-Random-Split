from typing import Optional, Dict, Any
from fastapi import FastAPI
from app.models.entities import User, UserRole

def serialize_user(user_data: dict) -> dict:
    """Convert MongoDB _id ObjectId to string and expose as both _id and id."""
    if not user_data:
        return user_data
    if "_id" in user_data:
        user_data["_id"] = str(user_data["_id"])
        user_data["id"] = user_data["_id"]   # ADD THIS — expose id field
    return user_data

async def get_user_by_email(app: FastAPI, email: str) -> Optional[User]:
    db = app.state.db
    if db is None:
        return None
    user_data = await db.users.find_one({"email": email})
    if user_data:
        return User(**serialize_user(user_data))
    return None

async def create_or_update_user(app: FastAPI, user_data: Dict[str, Any]) -> dict:
    db = app.state.db
    if db is None:
        raise RuntimeError("Database not initialized")

    user_to_save = User(**user_data)
    save_dict = {
        "email": user_to_save.email,
        "name": user_to_save.name,
        "role": user_to_save.role.value,
        "is_approved": user_to_save.is_approved,
        "supervisor_id": user_to_save.supervisor_id,
        "company_id": user_to_save.company_id,
    }

    existing = await db.users.find_one({"email": user_to_save.email})
    if existing:
        await db.users.update_one(
            {"email": user_to_save.email},
            {"$set": save_dict}
        )
        updated = await db.users.find_one({"email": user_to_save.email})
        return serialize_user(updated)
    else:
        result = await db.users.insert_one(save_dict)
        created = await db.users.find_one({"_id": result.inserted_id})
        return serialize_user(created)
