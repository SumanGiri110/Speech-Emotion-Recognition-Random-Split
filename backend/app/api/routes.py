from fastapi import FastAPI
from . import auth, admin, supervisor, user, analytics, alerts, config_endpoints, ws, profiles, sessions, companies, tenants

def register_routes(app: FastAPI) -> None:
    base = app.state.config.app.api_prefix
    app.include_router(auth.router, prefix=f"{base}/auth", tags=["auth"])
    app.include_router(admin.router, prefix=f"{base}/admin", tags=["admin"])
    app.include_router(supervisor.router, prefix=f"{base}/supervisor", tags=["supervisor"])
    app.include_router(user.router, prefix=f"{base}/user", tags=["user"])
    app.include_router(profiles.router, prefix=f"{base}/profiles", tags=["profiles"])
    app.include_router(sessions.router, prefix=f"{base}/sessions", tags=["sessions"])
    app.include_router(analytics.router, prefix=f"{base}/analytics", tags=["analytics"])
    app.include_router(alerts.router, prefix=f"{base}/alerts", tags=["alerts"])
    app.include_router(config_endpoints.router, prefix=f"{base}/config", tags=["config"])
    app.include_router(ws.router, prefix=f"{base}", tags=["ws"])
    app.include_router(companies.router, prefix=f"{base}/companies", tags=["companies"])
    app.include_router(tenants.router, prefix=f"{base}/tenants", tags=["tenants"])
