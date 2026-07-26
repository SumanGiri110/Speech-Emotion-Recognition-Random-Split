from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.security import verify_jwt
from app.services.emotion_service import EmotionService
from app.models.entities import User, UserRole
from app.core.config import AppConfig
import json
import base64
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

router = APIRouter()

active_connections: Dict[str, WebSocket] = {}


@router.websocket("/ws/emotion-stream")
async def emotion_stream(websocket: WebSocket):
    connection_id = None
    current_user = None

    try:
        # ── 1. Extract token ─────────────────────────────────────────────
        token = websocket.query_params.get("token")
        if not token:
            logger.warning("WS rejected: missing token")
            await websocket.close(code=4401, reason="missing_token")
            return

        # ── 2. Verify JWT ────────────────────────────────────────────────
        token_info = verify_jwt(token)
        if not token_info:
            logger.warning("WS rejected: invalid token")
            await websocket.close(code=4401, reason="invalid_token")
            return

        # ── 3. Check DB availability ─────────────────────────────────────
        app = websocket.app
        db = app.state.db
        if db is None:
            logger.error("WS rejected: database unavailable")
            await websocket.close(code=4500, reason="database_unavailable")
            return

        # ── 4. Look up user ──────────────────────────────────────────────
        email = token_info.get("email") or token_info.get("sub")
        if not email:
            logger.warning("WS rejected: no email in token")
            await websocket.close(code=4401, reason="no_email_in_token")
            return

        user_data = await db.users.find_one({"email": email})
        if not user_data:
            logger.warning(f"WS rejected: user not found for email={email}")
            await websocket.close(code=4401, reason="user_not_found")
            return

        # ── 5. Build User model ──────────────────────────────────────────
        user_data["id"] = str(user_data["_id"])
        user_data["_id"] = user_data["id"]

        try:
            current_user = User.model_validate(user_data)
        except Exception as e:
            logger.error(f"WS rejected: User model_validate failed: {e}")
            await websocket.close(code=4500, reason="user_parse_error")
            return

        connection_id = f"{current_user.id}_{websocket.client.host}_{websocket.client.port}"

        # ── 6. Role-based access control ─────────────────────────────────
        allowed_roles = [UserRole.EMPLOYEE, UserRole.SUPERVISOR, UserRole.ADMIN]
        if current_user.role not in allowed_roles:
            await websocket.close(code=4403, reason="forbidden_role")
            return

        if current_user.role in (UserRole.SUPERVISOR, UserRole.ADMIN) and not current_user.is_approved:
            await websocket.close(code=4403, reason="not_approved")
            return

        # ── 7. Accept connection ─────────────────────────────────────────
        await websocket.accept()
        active_connections[connection_id] = websocket
        logger.info(f"WS accepted: {connection_id} ({current_user.email})")

        # ── 8. Initialize services ───────────────────────────────────────
        config = AppConfig.load()
        service = EmotionService(app)

        await websocket.send_json({
            "type": "status",
            "message": "connected",
            "user_id": current_user.id,
            "timestamp": 0,
        })

        # ── 9. Main message loop ─────────────────────────────────────────
        while True:
            try:
                raw = await websocket.receive_text()

                if len(raw) > config.websocket.max_message_size:
                    await websocket.send_json({
                        "type": "error",
                        "message": "message_too_large",
                        "max_size": config.websocket.max_message_size,
                    })
                    continue

                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "error", "message": "invalid_json"})
                    continue

                await _process_message(websocket, current_user, service, msg, config)

            except WebSocketDisconnect:
                logger.info(f"WS client disconnected: {connection_id}")
                break
            except Exception as e:
                logger.error(f"WS message error for {connection_id}: {e}")
                try:
                    await websocket.send_json({
                        "type": "error",
                        "message": "processing_error",
                        "details": str(e),
                    })
                except Exception:
                    break  # socket is dead

    except WebSocketDisconnect:
        logger.info(f"WS disconnected (outer): {connection_id}")
    except Exception as e:
        logger.error(f"WS fatal error for {connection_id}: {e}", exc_info=True)
        try:
            await websocket.close(code=4500, reason=f"server_error: {str(e)}")
        except Exception:
            pass
    finally:
        if connection_id and connection_id in active_connections:
            del active_connections[connection_id]
        logger.info(f"WS cleaned up: {connection_id}")


async def _process_message(
    websocket: WebSocket,
    user: User,
    service: EmotionService,
    msg: Dict[str, Any],
    config: AppConfig,
) -> None:
    message_type = msg.get("type", "emotion_data")

    if message_type == "ping":
        await websocket.send_json({"type": "pong"})
        return

    if message_type == "emotion_data":
        if not any(key in msg for key in ["video", "audio"]):
            await websocket.send_json({
                "type": "error",
                "message": "missing_data",
                "details": "Either 'video' or 'audio' field is required",
            })
            return

        try:
            v_bytes = base64.b64decode(msg["video"]) if msg.get("video") else None
            a_bytes = base64.b64decode(msg["audio"]) if msg.get("audio") else None

            result = await service.process(user.id, user.company_id, v_bytes, a_bytes)

            await websocket.send_json({
                "type": "emotion_result",
                "data": result,
                "timestamp": 0,
            })

        except base64.binascii.Error:
            await websocket.send_json({"type": "error", "message": "invalid_base64"})
        except WebSocketDisconnect:
            raise  # let the outer loop handle it
        except Exception as e:
            logger.error(f"Emotion processing error: {e}", exc_info=True)
            try:
                await websocket.send_json({
                    "type": "error",
                    "message": "processing_error",
                    "details": str(e),
                })
            except Exception:
                raise WebSocketDisconnect(code=1006)
    else:
        await websocket.send_json({
            "type": "error",
            "message": "unknown_message_type",
            "received_type": message_type,
        })