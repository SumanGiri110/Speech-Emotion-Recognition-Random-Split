from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import jwt, JWTError
from google.auth.transport import requests
from google.oauth2 import id_token
from app.core.config import AppConfig

config = AppConfig.load()

def create_jwt(subject: str, role: str, company_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=config.secrets.jwt_expiration_minutes)
    payload = {
        "sub": subject,
        "role": role,
        "company_id": company_id,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, config.secrets.jwt_secret, algorithm=config.secrets.jwt_algorithm)

def verify_jwt(token: str) -> dict:
    try:
        data = jwt.decode(token, config.secrets.jwt_secret, algorithms=[config.secrets.jwt_algorithm])
        return {
            "email": data.get("sub", ""),
            "role": data.get("role", ""),
            "company_id": data.get("company_id"),
        }
    except JWTError:
        return {}

async def verify_google_id_token(token: str) -> Optional[dict]:
    try:
        print(f"DEBUG: verifying id_token with client_id={config.secrets.google_client_id}")
        idinfo = id_token.verify_oauth2_token(token, requests.Request(), config.secrets.google_client_id)
        return idinfo
    except ValueError as e:
        print(f"DEBUG: id_token verification failed: {str(e)}")  # Already exists
        return None
    except Exception as e:  # Catch ALL exceptions, not just ValueError
        print(f"DEBUG: id_token unexpected error: {type(e).__name__}: {str(e)}")
        return None

