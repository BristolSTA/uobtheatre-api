# pylint: skip-file

import os

from .common import *

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")  # type: ignore
CORS_ALLOWED_ORIGINS = [
    "https://uobtheatre.com",
    "https://staging.uobtheatre.com",
    "https://bristolsta.com",
    "https://staging.bristolsta.com",
]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Site
# https://docs.djangoproject.com/en/5.2/ref/settings/#allowed-hosts
INSTALLED_APPS += ("gunicorn",)  # type: ignore

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/
# http://django-storages.readthedocs.org/en/latest/index.html
INSTALLED_APPS += ("storages",)  # type: ignore

AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME")
AWS_DEFAULT_ACL = "public-read"
MEDIA_URL = f"https://s3.amazonaws.com/{AWS_STORAGE_BUCKET_NAME}/"

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
        "OPTIONS": {
            "access_key": AWS_ACCESS_KEY_ID,
            "secret_key": AWS_SECRET_ACCESS_KEY,
            "bucket_name": AWS_STORAGE_BUCKET_NAME,
            "default_acl": AWS_DEFAULT_ACL,
            "location": "media",
        },
    },
    "staticfiles": {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
        "OPTIONS": {
            "access_key": AWS_ACCESS_KEY_ID,
            "secret_key": AWS_SECRET_ACCESS_KEY,
            "bucket_name": AWS_STORAGE_BUCKET_NAME,
            "default_acl": AWS_DEFAULT_ACL,
            "location": "static",
        },
    },
}

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if sentry_dns := os.getenv("SENTRY_DNS"):
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=sentry_dns,
        integrations=[DjangoIntegration()],
        # Set traces_sample_rate to 1.0 to capture 100%
        # of transactions for performance monitoring.
        # We recommend adjusting this value in production.
        traces_sample_rate=0.01,
        # If you wish to associate users to errors (assuming you are using
        # django.contrib.auth) you may enable sending PII data.
        send_default_pii=True,
    )

# https://developers.google.com/web/fundamentals/performance/optimizing-content-efficiency/http-caching#cache-control
# Response can be cached by browser and any intermediary caches (i.e. it is "public") for up to 1 day
# 86400 = (60 seconds x 60 minutes x 24 hours)
AWS_HEADERS = {
    "Cache-Control": "max-age=86400, s-maxage=86400, must-revalidate",
}

EMAIL_BACKEND = (
    "anymail.backends.amazon_ses.EmailBackend"
    if env("EMAIL_ENABLED", default="no").lower()
    in ("yes", "y", "on", "true", "t", "1")
    else "django.core.mail.backends.console.EmailBackend"
)

from kombu.utils.url import safequote

safequote_aws_access_key_id = safequote(AWS_ACCESS_KEY_ID)
safequote_aws_secret_access_key = safequote(AWS_SECRET_ACCESS_KEY)

SQS_BROKER_URL = (
    f"sqs://{safequote_aws_access_key_id}:{safequote_aws_secret_access_key}@"
)
CELERY_BROKER_URL = SQS_BROKER_URL
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "queue_name_prefix": env("CELERY_QUEUE_PREFIX"),
    "region": env("AWS_DEFAULT_REGION", default="eu-west-2"),
}
