import os
import sys
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from cryptography.fernet import Fernet
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

TESTING = sys.argv[1:2] == ["test"]


def env(name, default=""):
    return os.environ.get(name, default).strip()


def env_bool(name, default=False):
    value = env(name)
    return value.lower() in ("1", "true", "yes") if value else default


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",")
            if item.strip()]


SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY is not set. See .env.example.")

# Encrypts provider credentials in the database. Comma separated when a key
# is being replaced: the first one encrypts.
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEY")
try:
    for key in FIELD_ENCRYPTION_KEYS:
        Fernet(key)
except ValueError:
    raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY is not a valid key.")
if not FIELD_ENCRYPTION_KEYS:
    raise ImproperlyConfigured(
        "FIELD_ENCRYPTION_KEY is not set. See .env.example.")

DEBUG = env_bool("DEBUG")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "account_api",
    "brand_api",
    "contact_api",
    "template_api",
    "message_api",
    "campaign_api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "KReachBackend.urls"
WSGI_APPLICATION = "KReachBackend.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", "kreach"),
        "USER": env("DB_USER", "kreach"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if TESTING:
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
else:
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_CACHE_URL", "redis://127.0.0.1:6379/11"),
    }}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://127.0.0.1:6379/10")
CELERY_TASK_DEFAULT_QUEUE = "kreach-default"
CELERY_TASK_IGNORE_RESULT = True
# Fail fast when the broker is down; the recovery job queues again later.
CELERY_BROKER_CONNECTION_TIMEOUT = 3
CELERY_BEAT_SCHEDULE = {
    "recover-messages": {
        "task": "message_api.recover_messages", "schedule": 60.0},
    "dispatch-campaigns": {
        "task": "campaign_api.dispatch_campaigns", "schedule": 10.0},
}
if TESTING:
    # Tests never reach a real broker, where a worker might act on them.
    CELERY_BROKER_URL = "memory://"

# The SMS gateway's address is the server's choice, never a brand's.
SONGBIRD_SMS_BASE_URL = env("SONGBIRD_SMS_BASE_URL", "")
SMS_TIMEOUT = int(env("SMS_TIMEOUT", "30"))
# Addresses recipients can reach, for unsubscribe links. Email is not sent
# until both are set.
PUBLIC_WEB_URL = env("PUBLIC_WEB_URL", "").rstrip("/")
PUBLIC_API_URL = env("PUBLIC_API_URL", "").rstrip("/")
SMTP_TIMEOUT = int(env("SMTP_TIMEOUT", "20"))
# true only on a developer machine testing against a local mail server.
ALLOW_PRIVATE_SMTP = env("ALLOW_PRIVATE_SMTP", "false").lower() == "true"
# Local hours when a send is warned about: from, until.
QUIET_HOURS = (int(env("QUIET_HOURS_START", "21")),
               int(env("QUIET_HOURS_END", "9")))

AUTH_USER_MODEL = "account_api.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# The web app's origins: allowed to call the API and to use the cookie.
FRONTEND_ORIGINS = env_list("FRONTEND_ORIGINS", "http://localhost:3000")
CORS_ALLOWED_ORIGINS = FRONTEND_ORIGINS
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/.*$"

REFRESH_COOKIE_NAME = "kreach_refresh"
# How long a just-used refresh token is accepted again, for a browser that
# never received the new one.
REFRESH_REUSE_SECONDS = 10
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "KReachBackend.core.pagination.Pagination",
    "EXCEPTION_HANDLER": "KReachBackend.core.exceptions.exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": env("LOGIN_THROTTLE_RATE", "10/min"),
        "unsubscribe": "60/min",
    },
    "NUM_PROXIES": int(env("TRUSTED_PROXY_COUNT", "0")),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # Changing a password ends the user's existing sessions.
    "CHECK_REVOKE_TOKEN": True,
}

SPECTACULAR_SETTINGS = {
    "ENUM_NAME_OVERRIDES": {
        "MessageStatusEnum": "message_api.models.Message.Status",
        "CampaignStatusEnum": "campaign_api.models.Campaign.Status",
        "ChannelEnum": "brand_api.models.Channel",
        "ContactStatusEnum": "contact_api.services.status.STATUSES",
    },
    "TITLE": "KReach API",
    "VERSION": "1",
    "SERVE_INCLUDE_SCHEMA": False,
}
