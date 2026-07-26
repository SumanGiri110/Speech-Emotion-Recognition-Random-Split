from typing import Optional, List, Dict
from pydantic import BaseModel, EmailStr, Field
from enum import Enum

class UserRole(str, Enum):
    ADMIN = "admin"
    SUPERVISOR = "supervisor"
    EMPLOYEE = "employee"

class User(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    email: EmailStr
    name: Optional[str] = None
    firstName: Optional[str] = None
    lastName: Optional[str] = None
    profileImageUrl: Optional[str] = None
    profile_image_url: Optional[str] = None
    role: UserRole
    is_approved: bool = False
    # Multi-tenant scoping
    company_id: Optional[str] = None
    # System admin is a special admin account not tied to a company.
    is_system_admin: bool = False
    supervisor_id: Optional[str] = None
    status: Optional[str] = None
    isOnline: Optional[bool] = None
    riskLevel: Optional[str] = None
    currentEmotion: Optional[str] = None
    cameraEnabled: Optional[bool] = None
    micEnabled: Optional[bool] = None
    userId: Optional[str] = None
    claims: Optional[dict] = None

    class Config:
        populate_by_name = True  # allows both 'id' and '_id'

class Company(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    name: str
    status: str = "pending"  # pending | approved
    # Admin user (company admin) email that must be approved by system admin.
    admin_email: EmailStr

    class Config:
        populate_by_name = True

class Alert(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    user_id: str
    session_id: Optional[str] = None
    company_id: Optional[str] = None
    level: str
    emotion: str
    score: float
    timestamp: float

    class Config:
        populate_by_name = True

class EmotionPoint(BaseModel):
    t: float
    video: Optional[Dict[str, float]] = None
    audio: Optional[Dict[str, float]] = None
    fused: Optional[Dict[str, float]] = None

class SessionAnalytics(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    user_id: str
    started_at: float
    ended_at: Optional[float] = None
    timeline: List[EmotionPoint] = []

    class Config:
        populate_by_name = True