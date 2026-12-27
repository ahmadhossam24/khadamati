import os
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-django-secret-key-0123456789")
os.environ.setdefault("OTP_PEPPER", "test-only-otp-pepper-distinct-0123456789")
os.environ["DJANGO_DEBUG"] = "1"
os.environ["OTP_PROVIDER"] = "console"
from .settings import *  # noqa: F403
# Django's test runner creates a separate PostgreSQL test database.
SECURE_SSL_REDIRECT = False

# Tests are isolated from an installation's live Redis; optional integration
# tests use an explicitly supplied separate broker.
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
