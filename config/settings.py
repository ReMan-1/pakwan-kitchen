"""
Django settings for the PAKWAN multi-brand cloud kitchen platform.

Two database profiles, selected with the PAKWAN_DB environment variable:
  * sqlite  — zero-dependency local development / automated tests
  * oracle  — production profile for Oracle 19c/21c/23ai (python-oracledb thin mode)

All secrets come from environment variables (see .env.example).
"""
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths & environment
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

import os  # noqa: E402  (after load_dotenv so .env values are visible)


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    return env(key, str(default)).strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-in-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [h.strip() for h in env("CSRF_TRUSTED_ORIGINS", "").split(",") if h.strip()]

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # third-party
    "rest_framework",
    # pakwan apps
    "apps.accounts",
    "apps.catalog",
    "apps.orders",
    "apps.inventory",
    "apps.dashboard",
    "apps.api",
    "apps.chat",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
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
                "apps.orders.context_processors.cart_summary",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Database — Oracle (production) or SQLite (development)
# ---------------------------------------------------------------------------

# Database — Oracle, PostgreSQL (production), or SQLite (development)
# ---------------------------------------------------------------------------
DATABASE_MODE = env(
    "PAKWAN_DB",
    "postgres" if env("DATABASE_URL") else "sqlite"
).strip().lower()

if DATABASE_MODE == "oracle":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.oracle",
            "NAME": env("ORACLE_SERVICE", "XEPDB1"),
            "USER": env("ORACLE_USER", "pakwan"),
            "PASSWORD": env("ORACLE_PASSWORD", ""),
            "HOST": env("ORACLE_HOST", "localhost"),
            "PORT": env("ORACLE_PORT", "1521"),
            "OPTIONS": {"service_name": env("ORACLE_SERVICE", "XEPDB1")},
            "CONN_MAX_AGE": 60,
        }
    }

elif DATABASE_MODE == "postgres":
    import dj_database_url

    DATABASES = {
        "default": dj_database_url.config(
            default=env("DATABASE_URL"),
            conn_max_age=600,
            ssl_require=True,
        )
    }

else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
    print("PAKWAN DATABASE MODE:", DATABASE_MODE)
print("PAKWAN DATABASE ENGINE:", DATABASES["default"]["ENGINE"])


AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    
]

# ---------------------------------------------------------------------------
# Custom user model & auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

# ---------------------------------------------------------------------------
# Email — while developing, reset mails are written as .eml files into
# .email_outbox/ so the whole flow is inspectable without SMTP credentials.
# For production set in .env:
#   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
#   EMAIL_HOST=smtp.example.com  EMAIL_PORT=587
#   EMAIL_HOST_USER=...          EMAIL_HOST_PASSWORD=...
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND") or "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = env("EMAIL_FILE_PATH") or str(BASE_DIR / ".email_outbox")
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = int(env("EMAIL_PORT") or 587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL") or "Pakwan <no-reply@pakwan.com.np>"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24  # reset links stay valid for 24 hours

# ---------------------------------------------------------------------------
# Internationalisation — Nepal
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Kathmandu"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
STATICFILES_STORAGE = "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# DRF — session auth keeps browser + API on one secure origin
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 24,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "120/min", "user": "300/min"},
}

# ---------------------------------------------------------------------------
# Payment gateways (real credentials required — see payments docs in README)
# ---------------------------------------------------------------------------
ESEWA = {
    "MERCHANT_CODE": env("ESEWA_MERCHANT_CODE", ""),
    "SECRET_KEY": env("ESEWA_SECRET_KEY", ""),
    # eSewa publishes fixed public test credentials; live values differ.
    "SUCCESS_URL": env("ESEWA_SUCCESS_URL", "") or env("PAKWAN_SITE_URL", "http://127.0.0.1:8000") + "/orders/payments/esewa/verify/",
    "FAILURE_URL": env("ESEWA_FAILURE_URL", "") or env("PAKWAN_SITE_URL", "http://127.0.0.1:8000") + "/orders/payments/esewa/verify/",
}
ESEWA_ENDPOINTS = {
    "test": "https://rc-epay.esewa.com.np/api/epay/main/v2/form",
    "live": "https://epay.esewa.com.np/api/epay/main/v2/form",
}
ESEWA_ENV = env("ESEWA_ENV", "test")

KHALTI = {
    "SECRET_KEY": env("KHALTI_SECRET_KEY", ""),
    "SITE_URL": env("KHALTI_SITE_URL", "") or env("PAKWAN_SITE_URL", "http://127.0.0.1:8000"),
}
KHALTI_ENDPOINTS = {
    "test": "https://a.khalti.com/api/v2/epayment/initiate/",
    "live": "https://pay.khalti.com/api/v2/epayment/initiate/",
}
KHALTI_ENV = env("KHALTI_ENV", "test")

# ---------------------------------------------------------------------------
# Security hardening (enabled automatically when DEBUG=False)
# ---------------------------------------------------------------------------
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "same-origin"
    # Reverse proxy / load balancer support
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
    USE_X_FORWARDED_PORT = True

# Whitenoise: serve static files efficiently in production
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = DEBUG

# Business rules
DELIVERY_FEE = 100            # NPR
FREE_DELIVERY_ABOVE = 1500    # NPR subtotal

# Kitchen service hours (Asia/Kathmandu) — drives the storefront status line.
KITCHEN_OPEN_HOUR = 10
KITCHEN_CLOSE_HOUR = 21
ORDER_NUMBER_PREFIX = "PKW"
