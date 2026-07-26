import os
from pathlib import Path
from typing import List, Optional, Dict
import yaml
from pydantic import BaseModel
from dotenv import load_dotenv

class AppSettings(BaseModel):
    name: str = "Emotion-Aware Support Backend"
    api_prefix: str = "/api"

class CORSSettings(BaseModel):
    allow_origins: List[str] = ["http://localhost:5000", "http://localhost:3000", "https://localhost:3000"]
    allow_methods: List[str] = ["GET", "POST", "PUT", "DELETE"]
    allow_headers: List[str] = ["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"]
    allow_credentials: bool = True

class RateLimitSettings(BaseModel):
    defaults: List[str] = ["200/minute"]

class LoggingSettings(BaseModel):
    level: str = "INFO"

class FeatureToggles(BaseModel):
    enable_video_emotion: bool = True
    enable_audio_emotion: bool = True
    enable_alerts: bool = True

class Thresholds(BaseModel):
    negative_emotion_threshold: float = 0.6
    high_stress_threshold: float = 0.8
    moderate_stress_threshold: float = 0.5
    low_confidence_neutral_threshold: float = 0.4
    min_display_confidence: float = 0.4
    alert_cooldown_seconds: int = 300  # 5 minutes between alerts for same user
    consecutive_negative_threshold: int = 3  # Number of consecutive negative emotions to trigger alert

class ModelSelection(BaseModel):
    video_model: str = "mobilevit"
    audio_model: str = "wav2vec2"
    fusion_strategy: str = "weighted_average"
    video_onnx_path: Optional[str] = None
    audio_onnx_path: Optional[str] = None

class AlertSettings(BaseModel):
    enable_severity_levels: bool = True
    warning_threshold: float = 0.5
    critical_threshold: float = 0.8
    auto_resolve_hours: int = 24  # Auto-resolve alerts after this many hours
    max_alerts_per_hour: int = 10  # Rate limiting for alerts

class WebSocketSettings(BaseModel):
    max_message_size: int = 5_000_000
    ping_interval_seconds: int = 20
    detection_interval_ms: int = 5000

class GoogleOAuthSettings(BaseModel):
    scopes: List[str] = ["openid", "email", "profile"]
    authorization_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url: str = "https://oauth2.googleapis.com/token"
    userinfo_url: str = "https://openidconnect.googleapis.com/v1/userinfo"

class FrontendConfigSettings(BaseModel):
    app_name: str = "EmotionSense"
    logo_url: str = "/logo.png"
    theme_colors: Dict[str, str] = {"primary": "#4F46E5", "secondary": "#6366F1"}
    taglines: List[str] = ["Understand Emotions, Enhance Support", "Real-time Emotional Intelligence for CX"]
    feature_flags: Dict[str, bool] = {"enable_dark_mode": True, "enable_supervisor_dashboard": True}
    dashboard_text: Dict[str, str] = {
        "welcome_admin": "Welcome, Admin! Manage your team and settings.",
        "welcome_supervisor": "Welcome, Supervisor! Monitor your employees' emotional interactions.",
        "welcome_employee": "Welcome, Employee! See your emotional insights.",
    }
    branding_settings: Dict[str, str] = {"font_family": "Inter, sans-serif", "button_style": "rounded"}

class Secrets(BaseModel):
    mongodb_uri: str
    jwt_secret: str
    jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
    jwt_expiration_minutes: int = int(os.getenv("JWT_EXPIRATION_MINUTES", 60))
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    admin_default_email: Optional[str] = None

class AppConfig(BaseModel):
    app: AppSettings
    cors: CORSSettings
    rate_limits: RateLimitSettings
    logging: LoggingSettings
    features: FeatureToggles
    thresholds: Thresholds
    model: ModelSelection
    websocket: WebSocketSettings
    alerts: AlertSettings
    google_oauth: GoogleOAuthSettings
    frontend_config: FrontendConfigSettings
    secrets: Secrets

    @staticmethod
    def load() -> "AppConfig":
        base_dir = Path(__file__).resolve().parents[2]
        env_path = base_dir / ".env"
        load_dotenv(env_path)
        
        app_config_path = base_dir / "config" / "app_config.yaml"
        with open(app_config_path, "r") as f:
            raw_app_config = yaml.safe_load(f) or {}
        
        frontend_config_path = base_dir / "config" / "frontend_config.yaml"
        with open(frontend_config_path, "r") as f:
            raw_frontend_config = yaml.safe_load(f) or {}

        secrets = Secrets(
            mongodb_uri=os.getenv("MONGODB_URI", ""),
            jwt_secret=os.getenv("JWT_SECRET", ""),
            google_client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
            google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
            google_redirect_uri=os.getenv("GOOGLE_REDIRECT_URI", ""),
            admin_default_email=os.getenv("ADMIN_DEFAULT_EMAIL"),
        )
        data = {
            "app": raw_app_config.get("app", {}),
            "cors": raw_app_config.get("cors", {}),
            "rate_limits": raw_app_config.get("rate_limits", {}),
            "logging": raw_app_config.get("logging", {}),
            "features": raw_app_config.get("features", {}),
            "thresholds": raw_app_config.get("thresholds", {}),
            "model": raw_app_config.get("model", {}),
            "websocket": raw_app_config.get("websocket", {}),
            "alerts": raw_app_config.get("alerts", {}),
            "google_oauth": raw_app_config.get("google_oauth", {}),
            "frontend_config": raw_frontend_config,
            "secrets": secrets.dict(),
        }
        return AppConfig(**data)
