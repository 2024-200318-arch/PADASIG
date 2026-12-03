from pathlib import Path
from decouple import Csv, config

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = config("SECRET_KEY")
DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="127.0.0.1,localhost", cast=Csv())
INSTALLED_APPS = [
    "config.apps.PadasigAdminConfig", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "accounts", "benefits", "announcements", "osca",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.SeniorSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "accounts.context_processors.senior_auth_context",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": config("DB_NAME", default="padasig_dev"),
    "USER": config("DB_USER", default="macbookpro"),
    "PASSWORD": config("DB_PASSWORD", default=""),
    "HOST": config("DB_HOST", default="127.0.0.1"),
    "PORT": config("DB_PORT", default="5432"),
}}
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "accounts.backends.SeniorIDBackend",
    "accounts.backends.StaffUsernameBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SENIOR_ID_PATTERN = r"^\d{5}$"
OSCA_HELP_DESK_PHONE = "8-6431-1111"
OSCA_HELP_DESK_EXT = "1152"
OSCA_HELP_DESK_TEL = "+6386431111"
HELP_DESK_NUMBER = f"{OSCA_HELP_DESK_PHONE} loc. {OSCA_HELP_DESK_EXT}"
INITIAL_SENIOR_PASSWORD = config("INITIAL_SENIOR_PASSWORD", default="")
DEMO_PASSWORD = config("DEMO_PASSWORD", default="ChangeMe123!")
# SMS delivery is opt-in. Credentials are read only by the backend and are
# deliberately unused while SMS_ENABLED is false.
SMS_PROVIDER = config("SMS_PROVIDER", default="textbee")
SMS_ENABLED = config("SMS_ENABLED", default=False, cast=bool)
TEXTBEE_API_KEY = config("TEXTBEE_API_KEY", default="")
TEXTBEE_DEVICE_ID = config("TEXTBEE_DEVICE_ID", default="")
TEXTBEE_BASE_URL = config(
    "TEXTBEE_BASE_URL", default="https://api.textbee.dev/api/v1"
).rstrip("/")
SMS_REQUEST_TIMEOUT_SECONDS = config(
    "SMS_REQUEST_TIMEOUT_SECONDS", default=10, cast=int
)
# Gemini classifies sanitized questions only. All factual responses remain local.
GEMINI_ENABLED = config("GEMINI_ENABLED", default=False, cast=bool)
GEMINI_API_KEY = config("GEMINI_API_KEY", default="")
GEMINI_MODEL = config("GEMINI_MODEL", default="") or "gemini-3.1-flash-lite"
GEMINI_TIMEOUT_SECONDS = config("GEMINI_TIMEOUT_SECONDS", default=10, cast=int)
GEMINI_ACCOUNT_REQUESTS_PER_HOUR = config(
    "GEMINI_ACCOUNT_REQUESTS_PER_HOUR", default=20, cast=int
)
GEMINI_APPLICATION_REQUESTS_PER_HOUR = config(
    "GEMINI_APPLICATION_REQUESTS_PER_HOUR", default=200, cast=int
)
CHATBOT_ACCOUNT_REQUESTS_PER_HOUR = config(
    "CHATBOT_ACCOUNT_REQUESTS_PER_HOUR", default=120, cast=int
)
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("fil", "Filipino")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Beneficiary PDFs must not be served as public media, even in development.
MEDIA_ROOT = BASE_DIR / "private_media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
LOGIN_URL = "/login/"
SENIOR_IDLE_SECONDS = 600
LOGIN_FAILURE_LIMIT = 5
LOGIN_LOCK_SECONDS = 900
DASHBOARD_LATEST_COUNT = 1
PADASIG_PUBLIC_BASE_URL = config("PADASIG_PUBLIC_BASE_URL", default="http://127.0.0.1:8002")
EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = config("EMAIL_HOST", default="")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="PADASIG <no-reply@localhost>")
PASSWORD_RESET_TIMEOUT = config("ACCOUNT_ACTIVATION_TIMEOUT_SECONDS", default=172800, cast=int)
INVITATION_MAX_ATTEMPTS = config("INVITATION_MAX_ATTEMPTS", default=5, cast=int)
INVITATION_RETRY_BASE_SECONDS = config("INVITATION_RETRY_BASE_SECONDS", default=60, cast=int)
INVITATION_RETRY_MAX_SECONDS = config("INVITATION_RETRY_MAX_SECONDS", default=3600, cast=int)
INVITATION_LOCK_TIMEOUT_SECONDS = config("INVITATION_LOCK_TIMEOUT_SECONDS", default=900, cast=int)
BULK_REGISTRATION_MAX_BYTES = config("BULK_REGISTRATION_MAX_BYTES", default=2097152, cast=int)
BULK_REGISTRATION_MAX_ROWS = config("BULK_REGISTRATION_MAX_ROWS", default=1000, cast=int)
BULK_REGISTRATION_DRAFT_TTL_SECONDS = config("BULK_REGISTRATION_DRAFT_TTL_SECONDS", default=7200, cast=int)
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
