from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import AppConfig
from app.core.logging import get_logger
from app.api.routes import register_routes
from app.db.mongo import init_db, close_db
from app.core.deps import get_current_user
from app.db.migrations import ensure_default_company_and_migrate
from app.ml.audio_service import shutdown_audio_executor
from app.ml.video_service import shutdown_video_executor

config = AppConfig.load()
get_logger(config.logging.level)
app = FastAPI(title=config.app.name)
app.state.config = config

@app.middleware("http")
async def authenticate_middleware(request: Request, call_next):
    # Skip authentication for these paths
    if request.method == "OPTIONS" or \
       request.url.path.startswith(f"{config.app.api_prefix}/auth") or \
       request.url.path.startswith(f"{config.app.api_prefix}/companies") or \
       request.url.path.startswith(f"{config.app.api_prefix}/config") or \
       request.url.path.startswith("/static") or \
       request.url.path == "/favicon.ico":
        response = await call_next(request)
        return response

    # Skip middleware authentication for WebSocket routes as they are handled in the route
    if request.scope.get("type") == "websocket" or request.url.path.startswith("/api/ws/"):
        return await call_next(request)

    try:
        user = await get_current_user(request)
        request.state.user = user
    except HTTPException as e:
        return Response(content=e.detail, status_code=e.status_code)
    except Exception:
        return Response(content="Internal server error during authentication", status_code=500)

    response = await call_next(request)
    return response

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=config.cors.allow_origins,
#     allow_credentials=config.cors.allow_credentials,
#     allow_methods=config.cors.allow_methods,
#     allow_headers=config.cors.allow_headers,
# )

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors.allow_origins + ["http://localhost:5000", "http://127.0.0.1:5000"],
    allow_credentials=config.cors.allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_routes(app)

@app.on_event("startup")
async def on_startup():
    init_db(app)
    await ensure_default_company_and_migrate(app)

@app.on_event("shutdown")
async def on_shutdown():
    # Ensure worker pools are released to avoid leaked semaphore warnings.
    shutdown_audio_executor()
    shutdown_video_executor()
    close_db(app)