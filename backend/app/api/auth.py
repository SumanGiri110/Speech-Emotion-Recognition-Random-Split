from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
from app.services.auth_service import process_google_oauth_code
from app.core.config import AppConfig
from app.models.entities import UserRole
from urllib.parse import urlencode

router = APIRouter()

class LoginCodeRequest(BaseModel):
    code: str
    role: UserRole
    name: str | None = None
    state: str | None = None
    companyId: str | None = None

@router.get("/google/login")
async def google_login(request: Request, role: UserRole, state: str | None = None, companyId: str | None = None):
    cfg = AppConfig.load()
    params = {
        "client_id": cfg.secrets.google_client_id,
        "redirect_uri": cfg.secrets.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(cfg.google_oauth.scopes),
        "access_type": "offline",
        "prompt": "consent",
        # We encode `role` and `companyId` in the `state` query param.
        # Format: role[,companyId][,state]
        "state": (
            f"{role.value},{companyId},{state}" if companyId and state else
            f"{role.value},{companyId}" if companyId else
            f"{role.value},{state}" if state else
            role.value
        ),
    }
    authorization_url = f"{cfg.google_oauth.authorization_url}?{urlencode(params)}"
    return {"authorization_url": authorization_url}

@router.get("/google/callback")
async def google_callback(request: Request, code: str, state: str | None = None):
    try:
        # Extract role + optional companyId from state parameter
        parts = state.split(',') if state else [UserRole.EMPLOYEE.value]
        role_str = parts[0]
        role = UserRole(role_str)
        company_id = parts[1] if len(parts) > 1 and parts[1] else None
        return await process_google_oauth_code(request.app, code, role, company_id=company_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid_role_in_state")
    except HTTPException as e:
        raise e
    except Exception:
        raise HTTPException(status_code=401, detail="invalid_oauth_callback")

@router.post("/google/exchange")
async def google_exchange(request: Request, body: LoginCodeRequest):
    try:
        return await process_google_oauth_code(
            request.app,
            body.code,
            body.role,
            body.name,
            company_id=body.companyId,
        )
    except HTTPException as e:
        raise e
    except Exception as e:
        import traceback
        print(f"DEBUG google_exchange unexpected error: {traceback.format_exc()}")
        raise HTTPException(status_code=401, detail=f"invalid_oauth_exchange: {type(e).__name__}: {str(e)}")