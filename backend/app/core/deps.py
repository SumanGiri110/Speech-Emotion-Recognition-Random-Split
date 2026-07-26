from typing import List, Union, Any
from fastapi import Request, HTTPException, Depends, WebSocket
from starlette.requests import HTTPConnection
from app.core.security import verify_jwt
from app.models.entities import User, UserRole
import logging
from app.core.config import AppConfig

logger = logging.getLogger(__name__)

_cfg = AppConfig.load()

async def get_current_user(request: HTTPConnection) -> User:
    # Try to get token from Authorization header (HTTP)
    token = None
    if isinstance(request, Request):
        authorization = request.headers.get("Authorization")
        if authorization:
            token = authorization.replace("Bearer ", "")
    
    # Try to get token from query parameters (WebSocket fallback)
    if not token:
        token = request.query_params.get("token")

    if not token:
        logger.warning(f"Missing token for request: {request.url}")
        raise HTTPException(status_code=401, detail="missing_token")

    info = verify_jwt(token)
    if not info:
        logger.warning(f"Invalid token provided for request: {request.url}")
        raise HTTPException(status_code=401, detail="invalid_token")

    # Access app state via request.app
    app: Any = request.app
    db = app.state.db
    if db is None:
        logger.error("Database not available")
        raise HTTPException(status_code=500, detail="database_not_available")

    user_data = await db.users.find_one({"email": info["email"]})
    if not user_data:
        logger.warning(f"User not found: {info['email']}")
        raise HTTPException(status_code=401, detail="invalid_user")

    # Mark system admin accounts for frontend/backend routing.
    user_data["is_system_admin"] = bool(
        _cfg.secrets.admin_default_email and user_data.get("email") == _cfg.secrets.admin_default_email
    )
    
    # Convert ObjectId to string
    if "_id" in user_data:
        user_data["_id"] = str(user_data["_id"])
        user_data["id"] = str(user_data["_id"])  # Add 'id' field for User model

    return User(**user_data)

def require_role(roles: List[str]):
    async def role_checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in roles:
            logger.warning(f"Access denied for user {current_user.email}. Role: {current_user.role}, Required: {roles}")
            raise HTTPException(status_code=403, detail="forbidden")

        # Supervisor and (non-system) admin accounts require explicit approval.
        if current_user.role in (UserRole.SUPERVISOR, UserRole.ADMIN) and not current_user.is_approved:
            logger.warning(f"Unapproved {current_user.role} access attempt: {current_user.email}")
            raise HTTPException(status_code=403, detail="not_approved")

        return current_user
    return role_checker

def require_self_or_role(roles: List[str]):
    """Allow access to own data or users with specified roles"""
    async def self_or_role_checker(
        current_user: User = Depends(get_current_user),
        target_user_id: str = None
    ):
        # Allow access to own data
        if target_user_id and target_user_id == current_user.id:
            return current_user
            
        # Allow access for specified roles
        if current_user.role in roles:
            if current_user.role in (UserRole.SUPERVISOR, UserRole.ADMIN) and not current_user.is_approved:
                logger.warning(f"Unapproved {current_user.role} access attempt: {current_user.email}")
                raise HTTPException(status_code=403, detail="not_approved")
            return current_user
            
        logger.warning(f"Access denied for user {current_user.email}. Cannot access other user's data")
        raise HTTPException(status_code=403, detail="forbidden")
    return self_or_role_checker