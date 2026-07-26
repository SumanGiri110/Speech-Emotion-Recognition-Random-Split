import requests
from fastapi import FastAPI, HTTPException
from app.services.user_service import create_or_update_user
from app.core.security import create_jwt, verify_google_id_token
from app.core.config import AppConfig
from app.models.entities import UserRole

config = AppConfig.load()

def exchange_code_for_tokens(code: str) -> dict:
    url = config.google_oauth.token_url
    payload = {
        "client_id": config.secrets.google_client_id,
        "client_secret": config.secrets.google_client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": config.secrets.google_redirect_uri,
    }
    print(f"DEBUG: exchanging code for tokens at {url} with redirect_uri={payload['redirect_uri']}")
    try:
        r = requests.post(url, data=payload, timeout=10)
        print(f"DEBUG: Google token response: {r.status_code} {r.text}")
        if r.status_code != 200:
            error_detail = "oauth_exchange_failed"
            try:
                error_body = r.json()
                error_detail = f"oauth_exchange_failed: {error_body.get('error_description', error_body.get('error', r.text))}"
            except Exception:
                error_detail = f"oauth_exchange_failed: {r.text}"
            raise HTTPException(status_code=401, detail=error_detail)
    except requests.RequestException as e:
        raise HTTPException(status_code=401, detail=f"oauth_exchange_error: {str(e)}")
    return r.json()

def fetch_userinfo(access_token: str) -> dict:
    url = config.google_oauth.userinfo_url
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code != 200:
            error_detail = "invalid_google_userinfo"
            try:
                error_body = r.json()
                error_detail = f"invalid_google_userinfo: {error_body.get('error_description', error_body.get('error', r.text))}"
            except Exception:
                error_detail = f"invalid_google_userinfo: {r.text}"
            raise HTTPException(status_code=401, detail=error_detail)
    except requests.RequestException as e:
        raise HTTPException(status_code=401, detail=f"google_userinfo_error: {str(e)}")
    return r.json()

async def process_google_oauth_code(
    app: FastAPI,
    code: str,
    role: UserRole,
    name: str | None = None,
    company_id: str | None = None,
) -> dict:
    tokens = exchange_code_for_tokens(code)

    idinfo = None
    if tokens.get("id_token"):
        idinfo = await verify_google_id_token(tokens.get("id_token", ""))
        if idinfo:
            print(f"DEBUG: id_token verified successfully, email={idinfo.get('email')}")
        else:
            print("DEBUG: id_token verification failed, falling back to userinfo endpoint")

    if not idinfo and tokens.get("access_token"):
        print("DEBUG: fetching userinfo via access_token")
        idinfo = fetch_userinfo(tokens["access_token"])

    if not idinfo or not idinfo.get("email"):
        raise HTTPException(status_code=401, detail="invalid_google_id_token")

    email = idinfo.get("email", "")
    
    db = app.state.db

    # Best-effort lookup of an existing user so re-login doesn't wipe approvals.
    existing_user = None
    if db is not None:
        existing_user = await db.users.find_one({"email": email})

    # Compute default company_id if missing.
    default_company_id = None
    if db is not None:
        default_company = await db.companies.find_one({"name": "DefaultCompany"})
        if default_company and "_id" in default_company:
            default_company_id = str(default_company["_id"])

    # Determine role + approval.
    if config.secrets.admin_default_email and email == config.secrets.admin_default_email:
        # System admin: not tied to a company.
        role_assigned = UserRole.ADMIN
        is_approved = True
        company_id_final = None
    else:
        # Caller-provided company takes precedence, otherwise preserve existing, else fall back.
        company_id_final = company_id or (existing_user.get("company_id") if existing_user else None) or default_company_id

        # is_approved is only ever carried over from an existing record when
        # that record's role already matches the role being requested here —
        # otherwise a role switch (e.g. an approved employee/supervisor
        # clicking "Log In as Admin") would silently inherit approval from
        # the old role instead of requiring fresh approval for the new one.
        already_has_role = bool(existing_user) and existing_user.get("role") == role.value

        if role == UserRole.ADMIN:
            # Company admin accounts are approved only by system admin.
            role_assigned = UserRole.ADMIN
            is_approved = bool(existing_user.get("is_approved")) if already_has_role else False
        elif role == UserRole.EMPLOYEE:
            role_assigned = UserRole.EMPLOYEE
            is_approved = bool(existing_user.get("is_approved")) if already_has_role else False
        elif role == UserRole.SUPERVISOR:
            role_assigned = UserRole.SUPERVISOR
            is_approved = bool(existing_user.get("is_approved")) if already_has_role else False
        else:
            role_assigned = UserRole.EMPLOYEE
            is_approved = False

    user_data = {
        "email": email,
        "name": name or idinfo.get("name", ""),
        "role": role_assigned,
        "is_approved": is_approved
        ,
        "company_id": company_id_final,
    }
    record = await create_or_update_user(app, user_data)
    print(f"DEBUG: creating JWT with email={record['email']}, role={record['role']}")
    jwt_token = create_jwt(record["email"], record["role"], record.get("company_id"))
    return {"token": jwt_token, "user": record}
