import os
import sys
import tempfile
from pathlib import Path

import dj_database_url

from .environment import STAGING, app_environment, app_version
from .storage_profiles import storage_profile

BASE_DIR = Path(__file__).resolve().parent.parent
APP_ENVIRONMENT = app_environment()
APP_VERSION = app_version()
# Fail safe: debug mode only when explicitly requested (development and CI set
# DEBUG=1). A missing variable never exposes debug pages or default secrets.
DEBUG = os.environ.get("DEBUG", "0") == "1"
SECRET_KEY = os.environ.get(
    "SECRET_KEY", "local-development-only-change-before-deployment"
)
if not DEBUG and SECRET_KEY == "local-development-only-change-before-deployment":
    raise RuntimeError("Set a secure SECRET_KEY before deployment")
ALLOWED_HOSTS = os.environ.get(
    "ALLOWED_HOSTS", "localhost,127.0.0.1,testserver" if DEBUG else ""
).split(",")
CSRF_TRUSTED_ORIGINS = list(
    filter(None, os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(","))
)
render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if render_hostname:
    ALLOWED_HOSTS.append(render_hostname)
    CSRF_TRUSTED_ORIGINS.append("https://" + render_hostname)
if not DEBUG and not os.environ.get("DATABASE_URL", "").startswith(
    ("postgres://", "postgresql://")
):
    raise RuntimeError(
        "Production requires a PostgreSQL DATABASE_URL; SQLite must not be used on ephemeral hosting."
    )

INSTALLED_APPS = [
    "config.apps.CompanyAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core.apps.CoreConfig",
    "inventory",
    "workflows.apps.WorkflowsConfig",
    "people.apps.PeopleConfig",
    "deviations.apps.DeviationsConfig",
    "chat.apps.ChatConfig",
    "ai_assistant.apps.AIAssistantConfig",
    "passkeys.apps.PasskeysConfig",
    "login_guard.apps.LoginGuardConfig",
    "device_sessions.apps.DeviceSessionsConfig",
    "face_login.apps.FaceLoginConfig",
    "activity_log.apps.ActivityLogConfig",
    "rental.apps.RentalConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Records what signed-in users do (owner request 02/12/2026).
    "activity_log.middleware.ActivityLogMiddleware",
    "passkeys.middleware.PasskeySessionMiddleware",
    "passkeys.middleware.AppLockMiddleware",
    "face_login.middleware.FaceGateMiddleware",
    "device_sessions.middleware.DeviceSessionMiddleware",
    "inventory.permission_middleware.FunctionAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "inventory.workspace.workspace_context",
                "passkeys.context.passkey_context",
                "config.context.environment_context",
                "login_guard.context.lockout_context",
                "face_login.context.face_context",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=60
    )
}
# The owner permits freely chosen passwords; storage still uses Django password hashing.
AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "vi"
TIME_ZONE = "Asia/Ho_Chi_Minh"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Gzip copies of static files at collectstatic (WhiteNoise serves them when the
# browser accepts gzip): the face sign-in runtime and models load ~3x faster.
# Collected names carry a hash of their content, so browsers load the new
# scripts and styles after each release (config/static_storage.py).
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.static_storage.HashedStaticStorage"},
}
if sys.argv[1:2] == ["test"]:
    # Tests render pages without collecting static files first; the hashed
    # storage is tested on its own (config/test_static_storage.py).
    STORAGES["staticfiles"] = {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"
    }
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Development database-file cap; production files are stored on Google Drive.
PRIVATE_MEDIA_LIMIT_BYTES = (
    int(os.environ.get("PRIVATE_MEDIA_LIMIT_MB", "100")) * 1024 * 1024
)
PRIVATE_MEDIA_PROVIDER = os.environ.get(
    "PRIVATE_MEDIA_PROVIDER", "database" if DEBUG else "drive"
)
GOOGLE_DRIVE_CLIENT_ID = os.environ.get("GOOGLE_DRIVE_CLIENT_ID", "")
GOOGLE_DRIVE_CLIENT_SECRET = os.environ.get("GOOGLE_DRIVE_CLIENT_SECRET", "")
GOOGLE_PICKER_API_KEY = os.environ.get("GOOGLE_PICKER_API_KEY", "")
GOOGLE_CLOUD_PROJECT_NUMBER = os.environ.get("GOOGLE_CLOUD_PROJECT_NUMBER", "")
GOOGLE_DRIVE_EXPECTED_FOLDER_ID = os.environ.get(
    "GOOGLE_DRIVE_EXPECTED_FOLDER_ID", "1ZR6b7rB5KJOh9LjSkoVIcFqEKHp5o0Mp"
)
if APP_ENVIRONMENT == STAGING:
    # Staging is isolated by construction: files stay in its own test database
    # and Google credentials are discarded even if they were set by mistake.
    PRIVATE_MEDIA_PROVIDER = "database"
    GOOGLE_DRIVE_CLIENT_ID = GOOGLE_DRIVE_CLIENT_SECRET = ""
    GOOGLE_PICKER_API_KEY = GOOGLE_CLOUD_PROJECT_NUMBER = ""
    EMAIL_BACKEND = "config.mail.StagingBlockedEmailBackend"
# Owner opt-in to test Trợ lý AI v2 on staging with a staging-only Groq key.
STAGING_ALLOW_GROQ = (
    APP_ENVIRONMENT == STAGING and os.environ.get("STAGING_ALLOW_GROQ") == "1"
)
INVENTORY_COMPANY_NAME = os.environ.get("INVENTORY_COMPANY_NAME", "DHD")
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
# Password-login lockout (login_guard). Render's proxy appends the client IP to
# X-Forwarded-For, so one trusted hop there; elsewhere REMOTE_ADDR is used.
LOGIN_USER_MAX_FAILURES = 5
LOGIN_IP_MAX_FAILURES = 20
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_LOCK_SECONDS = 15 * 60
LOGIN_TRUSTED_PROXY_HOPS = int(
    os.environ.get("LOGIN_TRUSTED_PROXY_HOPS", "1" if render_hostname else "0")
)
# Bank-style sessions (owner requests 24/11/2026, "giống app ACB"): closing the
# browser or the home-screen app ends the session, and leaving the app or not
# touching it asks for Face ID or the password again (passkeys app lock).
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 12 * 60 * 60
APP_LOCK_ENABLED = os.environ.get("APP_LOCK_ENABLED", "1") == "1"
APP_LOCK_AWAY_SECONDS = int(os.environ.get("APP_LOCK_AWAY_SECONDS", "60"))
APP_LOCK_IDLE_SECONDS = int(os.environ.get("APP_LOCK_IDLE_SECONDS", "300"))
APP_LOCK_SERVER_GAP_SECONDS = int(os.environ.get("APP_LOCK_SERVER_GAP_SECONDS", "120"))
# Face sign-in with the software's own camera recognition (owner request
# 30/11/2026). FACE_LOGIN_ENABLED=0 switches it off at once (emergency switch).
FACE_LOGIN_ENABLED = os.environ.get("FACE_LOGIN_ENABLED", "0") == "1"
FACE_TEMPLATE_KEY = os.environ.get("FACE_TEMPLATE_KEY", "")
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Optional, confirmed per-database budget in MiB. Leave unset if the cloud quota
# covers multiple databases/branches; provider usage remains the source of truth.
# Neon API (free, read only) for the whole-project / whole-account storage on
# the storage page (owner request 01/12/2026). Both empty: the page says how.
NEON_API_KEY = os.environ.get("NEON_API_KEY", "")
NEON_PROJECT_ID = os.environ.get("NEON_PROJECT_ID", "")
if APP_ENVIRONMENT == STAGING:
    NEON_API_KEY = ""  # staging never reads the company's Neon account
DATABASE_STORAGE_LIMIT_MB = os.environ.get("DATABASE_STORAGE_LIMIT_MB") or None
if DATABASE_STORAGE_LIMIT_MB is not None:
    if (
        not DATABASE_STORAGE_LIMIT_MB.isascii()
        or not DATABASE_STORAGE_LIMIT_MB.isdigit()
        or not 1 <= int(DATABASE_STORAGE_LIMIT_MB) <= 10**9
    ):
        raise RuntimeError(
            "DATABASE_STORAGE_LIMIT_MB must be a positive MiB budget or unset"
        )
    DATABASE_STORAGE_LIMIT_MB = int(DATABASE_STORAGE_LIMIT_MB)

# Recomputable admin metadata must survive redirects between web workers.
# No business rows, OAuth tokens or uploaded files are stored in this alias.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "storage": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": str(Path(tempfile.gettempdir()) / "dhd-storage-metadata"),
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": 200},
    },
}

# Owner-confirmed plan for this deployment; no Neon API key is stored or needed.
CONFIRMED_DATABASE_STORAGE_PROFILE = storage_profile(
    render_hostname, DATABASES["default"].get("HOST", "")
)

# Optional coturn REST credentials. No third-party paid service is created automatically.
CHAT_TURN_URLS = os.environ.get("CHAT_TURN_URLS", "")
CHAT_TURN_SECRET = os.environ.get("CHAT_TURN_SECRET", "")
if any(
    not x.strip().startswith(("turn:", "turns:"))
    for x in CHAT_TURN_URLS.split(",")
    if x.strip()
):
    raise RuntimeError("CHAT_TURN_URLS must contain turn: or turns: URLs")

# Passkeys are bound to a deployment-controlled hostname, never an HTTP Host header.
PASSKEY_ENABLED = os.environ.get("PASSKEY_ENABLED", "1") == "1"
PASSKEY_RP_ID = os.environ.get(
    "PASSKEY_RP_ID", render_hostname or ("localhost" if DEBUG else "")
)
PASSKEY_ORIGIN = os.environ.get(
    "PASSKEY_ORIGIN",
    ("https://" + PASSKEY_RP_ID)
    if PASSKEY_RP_ID and not DEBUG
    else ("http://localhost" if DEBUG else ""),
)
