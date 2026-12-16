import environ
from pathlib import Path
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="unsafe-development-key")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "auth_usuarios",
    "empresas",
    "empleados",
    "contratos",
    "documentos",
    "seguridad_social",
    "dotacion",
    "integraciones_comerciales",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
AUTH_USER_MODEL = "auth_usuarios.UsuarioGesDoc"
AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
MAX_FILE_UPLOAD_SIZE_MB = env.int("MAX_FILE_UPLOAD_SIZE_MB", default=20)
CLAMAV_HOST = env("CLAMAV_HOST", default="127.0.0.1")
CLAMAV_PORT = env.int("CLAMAV_PORT", default=3310)
CLAMAV_TIMEOUT_SECONDS = env.float("CLAMAV_TIMEOUT_SECONDS", default=120.0)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

FRONTEND_ORIGINS = env.list("FRONTEND_ORIGINS", default=["http://localhost:8080"])
CORS_ALLOWED_ORIGINS = FRONTEND_ORIGINS
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SSO_COOKIE_DOMAIN = env("SSO_COOKIE_DOMAIN", default=".shalombiladi.com")
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
if env.bool("TRUST_PROXY_SSL_HEADER", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
OIDC_USERINFO_URL = env("OIDC_USERINFO_URL", default="https://auth.shalombiladi.com/oauth/userinfo.php")
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHE_URL = env("CACHE_URL", default=REDIS_URL)
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=20)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="")
NOTIFICATION_APP_URL = env(
    "NOTIFICATION_APP_URL", default="https://gestion.shalombiladi.com"
)
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured("EMAIL_USE_TLS y EMAIL_USE_SSL no pueden estar activos a la vez.")
SHALOM_BILADI_API_BASE_URL = env(
    "API_BASE_URL", default=env("SHALOM_BILADI_API_BASE_URL", default="")
)
SHALOM_BILADI_API_TOKEN = env(
    "API_TOKEN", default=env("SHALOM_BILADI_API_TOKEN", default="")
)
TRANSLATION_PROVIDER_URL = env(
    "TRANSLATION_PROVIDER_URL",
    default="http://127.0.0.1:11434/api/chat",
)
TRANSLATION_MODEL = env("TRANSLATION_MODEL", default="qwen3:1.7b")
TRANSLATION_TIMEOUT_SECONDS = env.float("TRANSLATION_TIMEOUT_SECONDS", default=90.0)
TRANSLATION_CACHE_TIMEOUT = env.int("TRANSLATION_CACHE_TIMEOUT", default=86400)
TRANSLATION_BASE_LANGUAGE = env("TRANSLATION_BASE_LANGUAGE", default="es")
TRANSLATION_ACTIVE_LANGUAGES = env.list(
    "TRANSLATION_ACTIVE_LANGUAGES", default=["es", "en", "pt", "fr"]
)
if TRANSLATION_BASE_LANGUAGE not in TRANSLATION_ACTIVE_LANGUAGES:
    raise ImproperlyConfigured(
        "TRANSLATION_BASE_LANGUAGE debe estar incluido en TRANSLATION_ACTIVE_LANGUAGES."
    )
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "gesdoc-default",
    },
    "translation": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": CACHE_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
    },
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["auth_usuarios.authentication.OIDCUserInfoAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "30/min", "user": "300/min"},
}

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_BEAT_SCHEDULE = {
    "calcular-alertas-de-vencimiento-diarias": {
        "task": "auth_usuarios.tasks.generar_alertas_vencimiento",
        "schedule": crontab(hour=7, minute=0),
    },
}
if EMAIL_HOST and DEFAULT_FROM_EMAIL:
    CELERY_BEAT_SCHEDULE["enviar-notificaciones-pendientes"] = {
        "task": "auth_usuarios.tasks.enviar_notificaciones_pendientes",
        "schedule": 300.0,
    }
