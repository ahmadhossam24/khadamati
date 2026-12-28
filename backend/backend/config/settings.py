import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
OTP_PEPPER = os.environ.get("OTP_PEPPER", "")
if len(SECRET_KEY) < 32 or len(OTP_PEPPER) < 32 or SECRET_KEY == OTP_PEPPER:
    raise ImproperlyConfigured("Set distinct DJANGO_SECRET_KEY and OTP_PEPPER (32+ characters each).")
OTP_PROVIDER = os.getenv("OTP_PROVIDER", "disabled")
if OTP_PROVIDER not in {"console", "disabled"} or (OTP_PROVIDER == "console" and not DEBUG):
    raise ImproperlyConfigured("Console OTP is development-only; real delivery is not implemented.")
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = [s for s in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if s]
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "rest_framework", "apps.accounts.apps.AccountsConfig",
    "apps.catalog", "apps.bookings", "apps.feedback", "apps.notifications", "apps.opportunities", "apps.support", "apps.realtime",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("POSTGRES_DB", "fixpro"),
    "USER": os.environ.get("POSTGRES_USER", "fixpro"),
    "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
    "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
    "PORT": os.environ.get("POSTGRES_PORT", "5432"),
}}
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en-us"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 12 * 60 * 60
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
# Enable ONLY behind a proxy that strips and overwrites this header.
if os.getenv("TRUST_HTTPS_PROXY", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}

# Never expose MEDIA_ROOT via a public URL route.
MEDIA_ROOT = Path(os.environ.get("FIXPRO_MEDIA_ROOT", BASE_DIR / "media"))
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 5

# Stage 8: explicit browser origins; do not use wildcard origins for session cookies.
WEBSOCKET_ALLOWED_ORIGINS = [s.strip() for s in os.getenv(
    "WEBSOCKET_ALLOWED_ORIGINS", ",".join(CSRF_TRUSTED_ORIGINS) or
    ("http://localhost:3000,http://127.0.0.1:3000" if DEBUG else "")
).split(",") if s.strip()]
if "*" in WEBSOCKET_ALLOWED_ORIGINS or any("*" in origin for origin in WEBSOCKET_ALLOWED_ORIGINS):
    raise ImproperlyConfigured("WebSocket origins must be explicit.")
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            # Channels uses a 5s blocking Redis read. Redis-py 8 defaults to
            # a 5s socket read timeout, which races normal idle reads.
            "hosts": [{
                "address": os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
                "socket_timeout": 15,
                "socket_connect_timeout": 5,
            }],
            "prefix": "fixpro",
            "capacity": 100,
            "expiry": 30,
            "group_expiry": 86400,
        },
    },
}
