import os
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv as _load_dotenv

# Load the project .env first (so the server matches the key the user just gave us).
_env_path = Path(__file__).resolve().parent / ".env"
if _env_path.exists():
    _load_dotenv(str(_env_path))


def _bool(name, default="false"):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)

    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/agripulse")
    MONGO_DB = os.getenv("MONGO_DB", "agripulse")

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@agripulse.local")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@123")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Cooperative Admin")

    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    PORT = int(os.getenv("PORT", "5000"))

    # OpenWeatherMap API (optional, deterministic fallback engine used if unset)
    OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip()

    # NPK deficiency thresholds (mg/kg) - section 3.3 of the spec
    NPK_THRESHOLDS = {"nitrogen": 40.0, "phosphorus": 28.0, "potassium": 100.0}

    # Environmental & Weather Alert thresholds
    WEATHER_ALERT_THRESHOLDS = {
        "max_air_temp": 38.0,    # °C Heatwave risk
        "min_air_temp": 10.0,    # °C Frost / cold damage risk
        "max_humidity": 85.0,    # % Fungal pathogen risk
        "min_moisture": 25.0,    # % Severe drought stress
        "max_moisture": 90.0,    # % Waterlogging risk
        "min_ph": 5.5,           # Acidic soil
        "max_ph": 8.0,           # Alkaline soil
    }

    # Scheduled weather-alert worker (section 16.2)
    ALERT_WORKER_ENABLED = _bool("ALERT_WORKER_ENABLED", "true")
    ALERT_REFRESH_MINUTES = int(os.getenv("ALERT_REFRESH_MINUTES", "15"))
    ALERT_COOLDOWN_MINUTES = int(os.getenv("ALERT_COOLDOWN_MINUTES", "360"))

    # Irrigation running-cost defaults (NF-21)
    ELECTRICITY_TARIFF = float(os.getenv("ELECTRICITY_TARIFF", "6.5"))
    DIESEL_PRICE = float(os.getenv("DIESEL_PRICE", "92.0"))

    # Where uploaded leaf images are stored for crop-health analysis
    UPLOAD_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "uploads"))
    MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB
