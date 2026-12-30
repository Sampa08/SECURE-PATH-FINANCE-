"""
Base settings shared by all environments.
"""
import os
from pathlib import Path
import environ

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # secure_path_finance/

# Load .env file from project root
env = environ.Env()
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# ---------------------------------------------------------------------------
# Application definition
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

LOCAL_APPS = [
    "apps.accounts",
    "apps.audit",
    "apps.loans",
    "apps.collateral",
    "apps.repayments",
    "apps.notifications",
    "apps.dashboard",
    "apps.expenses",
]

INSTALLED_APPS = DJANGO_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.audit.middleware.AuditMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Database
# Railway injects DATABASE_URL automatically when a Postgres plugin is added.
# That takes priority over all other DB settings.
# For local dev, DB_ENGINE controls which backend to use.
# ---------------------------------------------------------------------------
import dj_database_url as _dj_db_url

_database_url = env("DATABASE_URL", default=None)

if _database_url:
    # Railway / any host that provides a DATABASE_URL
    DATABASES = {
        "default": _dj_db_url.config(
            default=_database_url,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
else:
    _db_engine = env("DB_ENGINE", default="sqlite")

    if _db_engine == "mysql":
        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.mysql",
                "NAME": env("DB_NAME", default="secure_path_finance"),
                "USER": env("DB_USER", default="root"),
                "PASSWORD": env("DB_PASSWORD", default=""),
                "HOST": env("DB_HOST", default="127.0.0.1"),
                "PORT": env("DB_PORT", default="3306"),
                "OPTIONS": {
                    "charset": "utf8mb4",
                    "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
                },
            }
        }
    elif _db_engine == "postgres":
        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": env("DB_NAME", default="secure_path_finance"),
                "USER": env("DB_USER", default="postgres"),
                "PASSWORD": env("DB_PASSWORD", default=""),
                "HOST": env("DB_HOST", default="127.0.0.1"),
                "PORT": env("DB_PORT", default="5432"),
            }
        }
    else:
        # SQLite — default, zero configuration required
        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": BASE_DIR / "db.sqlite3",
            }
        }

# ---------------------------------------------------------------------------
# Custom user model
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    "apps.accounts.backends.EmailBackend",
    "apps.accounts.backends.PhoneOTPBackend",
    "django.contrib.auth.backends.ModelBackend",
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "accounts:login"

# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Lusaka"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media files
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

MEDIA_URL = env("MEDIA_URL", default="/media/")
MEDIA_ROOT = BASE_DIR / env("MEDIA_ROOT", default="media")

# ---------------------------------------------------------------------------
# Media storage
#
# Railway's filesystem is ephemeral, so media must live off-container. Pick a
# backend with environment variables (highest precedence first):
#
#   1. S3-compatible object store  -> set AWS_STORAGE_BUCKET_NAME (+ endpoint)
#      e.g. MinIO self-hosted in Zambia, or any S3-compatible provider.
#   2. Cloudinary                  -> set CLOUDINARY_URL
#      (cloudinary://api_key:api_secret@cloud_name)
#   3. Local filesystem            -> default; only suitable for development.
#
# Whichever backend is used, reads still pass through serve_private_media
# (see config/storage.py), so media is never publicly reachable.
# ---------------------------------------------------------------------------
_s3_bucket = env("AWS_STORAGE_BUCKET_NAME", default=None)
_cloudinary_url = env("CLOUDINARY_URL", default=None)

if _s3_bucket:
    AWS_STORAGE_BUCKET_NAME = _s3_bucket
    AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID", default=None)
    AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY", default=None)
    AWS_S3_ENDPOINT_URL = env("AWS_S3_ENDPOINT_URL", default=None)
    AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="us-east-1")
    # "path" addressing works with MinIO and most non-AWS endpoints.
    AWS_S3_ADDRESSING_STYLE = env("AWS_S3_ADDRESSING_STYLE", default="path")
    AWS_S3_SIGNATURE_VERSION = "s3v4"
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = False
    AWS_DEFAULT_ACL = None
    DEFAULT_FILE_STORAGE = "config.storage.PrivateMediaS3Storage"
elif _cloudinary_url:
    import cloudinary
    cloudinary.config(cloudinary_url=_cloudinary_url)
    INSTALLED_APPS += ["cloudinary_storage", "cloudinary"]  # noqa
    DEFAULT_FILE_STORAGE = "config.storage.PrivateMediaCloudinaryStorage"

# ---------------------------------------------------------------------------
# Default primary key
# ---------------------------------------------------------------------------
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# OTP settings
# ---------------------------------------------------------------------------
OTP_EXPIRY_MINUTES = env.int("OTP_EXPIRY_MINUTES", default=10)
OTP_LENGTH = env.int("OTP_LENGTH", default=6)

# ---------------------------------------------------------------------------
# SMS backend
# ---------------------------------------------------------------------------
SMS_BACKEND = env("SMS_BACKEND", default="console")  # 'console' | 'africastalking' | 'zambox'
AT_USERNAME = env("AT_USERNAME", default="sandbox")
AT_API_KEY = env("AT_API_KEY", default="")
AT_SENDER_ID = env("AT_SENDER_ID", default="SPFinance")

# Zambox (https://zambox.zambrite.com) — local Zambian SMS/OTP gateway
ZAMBOX_API_KEY = env("ZAMBOX_API_KEY", default="")
ZAMBOX_SENDER_ID = env("ZAMBOX_SENDER_ID", default="")  # approved sender ID; blank → ZAMSMS
ZAMBOX_API_URL = env("ZAMBOX_API_URL", default="https://zambox.zambrite.com")

# ---------------------------------------------------------------------------
# Session security
# ---------------------------------------------------------------------------
SESSION_COOKIE_AGE = 60 * 60 * 8  # 8 hours
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
