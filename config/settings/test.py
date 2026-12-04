"""
GLORYBELLE — Test Settings.

Usage: DJANGO_SETTINGS_MODULE=config.settings.test

Tests run on PostgreSQL (same engine as production) so that behaviour such as
select_for_update() row locking is actually exercised. The database comes from
DATABASE_URL; pytest-django creates a separate `test_<name>` database, so your
dev data is never touched. The DB user must be allowed to CREATE DATABASE
(the docker-compose Postgres user is).

Start the database first:  docker compose up -d db
Redis is NOT required: cache is in-memory and Celery runs eagerly.
"""
from .local import *  # noqa: F401, F403

# Tests describe production media behaviour unless they opt into local storage.
ADMIN_MEDIA_LOCAL = False
ADMIN_MEDIA_PUBLIC_BASE_URL = config("ADMIN_MEDIA_PUBLIC_BASE_URL", default="")  # noqa: F405

SECRET_KEY = "test-only-secret-key-that-is-at-least-thirty-two-bytes"

# =============================================================================
# Cache — local memory (no Redis required)
# =============================================================================
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# =============================================================================
# Session — DB-backed for tests (no Redis required)
# =============================================================================
SESSION_ENGINE = "django.contrib.sessions.backends.db"

# =============================================================================
# Celery — always eager in tests (synchronous execution)
# =============================================================================
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# =============================================================================
# Password hashing — fast hasher for tests
# =============================================================================
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# =============================================================================
# Stripe — test mode placeholders
# =============================================================================
STRIPE_SECRET_KEY = "sk_test_placeholder"
STRIPE_WEBHOOK_SECRET = "whsec_placeholder"

# External integrations must never be called by the test suite.
FATTURA24_API_KEY = "placeholder"
SENDGRID_API_KEY = "placeholder"
