import os
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-before-production")
    FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
    FLASK_PORT = _int("FLASK_PORT", 8000)
    FLASK_DEBUG = _bool("FLASK_DEBUG", False)

    PORTAL_NAME = os.getenv("PORTAL_NAME", "Guest WiFi")
    VENUE_NAME = os.getenv("VENUE_NAME", "Welcome")
    ACCESS_MINUTES = _int("ACCESS_MINUTES", 60)

    UNIFI_BASE_URL = os.getenv("UNIFI_BASE_URL", "https://127.0.0.1:8443")
    UNIFI_SITE = os.getenv("UNIFI_SITE", "default")
    UNIFI_USERNAME = os.getenv("UNIFI_USERNAME", "admin")
    UNIFI_PASSWORD = os.getenv("UNIFI_PASSWORD", "admin")
    UNIFI_VERIFY_SSL = _bool("UNIFI_VERIFY_SSL", False)
    UNIFI_TIMEOUT_SECONDS = _int("UNIFI_TIMEOUT_SECONDS", 8)
    UNIFI_RETRY_COUNT = _int("UNIFI_RETRY_COUNT", 2)
    UNIFI_ENABLE_AUTH = _bool("UNIFI_ENABLE_AUTH", True)
    UNIFI_ENABLE_BLOCK = _bool("UNIFI_ENABLE_BLOCK", False)

    FIREBASE_WEB_API_KEY = os.getenv("FIREBASE_WEB_API_KEY", "")
    FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
    FIREBASE_CREDENTIALS_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    FIREBASE_CREDENTIALS_JSON = os.getenv("FIREBASE_CREDENTIALS_JSON", "")
    FIREBASE_AUTH_REST_BASE_URL = os.getenv(
        "FIREBASE_AUTH_REST_BASE_URL",
        "https://identitytoolkit.googleapis.com/v1",
    )
    FIREBASE_USERS_COLLECTION = os.getenv("FIREBASE_USERS_COLLECTION", "users")
    FIREBASE_CARNET_INDEX_COLLECTION = os.getenv("FIREBASE_CARNET_INDEX_COLLECTION", "carnet_index")

    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

    RATE_LIMIT_WINDOW_SECONDS = _int("RATE_LIMIT_WINDOW_SECONDS", 60)
    RATE_LIMIT_MAX_REQUESTS = _int("RATE_LIMIT_MAX_REQUESTS", 20)
    RATE_LIMIT_REDIS_ENABLED = _bool("RATE_LIMIT_REDIS_ENABLED", False)

    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    QUEUE_ENABLED = _bool("QUEUE_ENABLED", False)
    QUEUE_NAME = os.getenv("QUEUE_NAME", "portal-jobs")

    DEFAULT_REDIRECT_URL = os.getenv("DEFAULT_REDIRECT_URL", "https://www.google.com")
    ALLOWED_REDIRECT_SCHEMES = {"http", "https"}

    CLIENT_MAC_PARAM_NAMES = (
        "mac",
        "client_mac",
        "clientMac",
        "clientmac",
        "station_mac",
        "stationMac",
        "station",
        "sta",
        "client",
        "client_id",
        "clientId",
    )
    UNIFI_CONTEXT_PARAM_NAMES = ("ap", "id", "ssid", "url", "t")
    FORM_FIELD_PARAM_NAMES = (
        "first_name",
        "last_name",
        "email",
        "carnet",
        "password",
        "accept_terms",
    )

    @classmethod
    def normalized_unifi_base_url(cls) -> str:
        return cls.UNIFI_BASE_URL.rstrip("/")

    @classmethod
    def safe_default_redirect(cls) -> str:
        parsed = urlparse(cls.DEFAULT_REDIRECT_URL)
        if parsed.scheme in cls.ALLOWED_REDIRECT_SCHEMES and parsed.netloc:
            return cls.DEFAULT_REDIRECT_URL
        return "https://www.google.com"
