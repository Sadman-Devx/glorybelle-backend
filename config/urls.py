"""
Root URL Configuration for GLORYBELLE.
"""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from core.health import health

class ReadOnlySwaggerView(SpectacularSwaggerView):
    """
    Swagger UI is an HTML page: it only answers GET/HEAD. drf-spectacular lets OPTIONS through to
    DRF's metadata renderer, which has no template for this view and raised TemplateDoesNotExist
    (an HTTP 500 for a plain `OPTIONS /api/docs/`).
    """

    http_method_names = ["get", "head"]


urlpatterns = [
    # Healthcheck (Docker / load balancer)
    path("health/", health, name="health"),
    # Admin language switcher
    path("i18n/", include("django.conf.urls.i18n")),
    # Admin
    path("admin/", admin.site.urls),
    # API — each app registers its own routes
    path("api/admin/", include("admin_api.urls")),
    path("api/", include("apps.catalog.urls")),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.cart.urls")),
    path("api/", include("apps.enquiries.urls")),
    path("api/site-content/", include("apps.site_content.urls")),
    path("api/", include("apps.orders.urls")),
    path("api/", include("apps.payments.urls")),
    path("api/", include("apps.wishlist.urls")),
    path("api/", include("apps.reviews.urls")),
    path("api/", include("apps.newsletter.urls")),
    # OpenAPI schema & docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        ReadOnlySwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]

# Debug toolbar — only in DEBUG mode
from django.conf import settings

if settings.DEBUG:
    try:
        import debug_toolbar

        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
        ] + urlpatterns
    except ImportError:
        pass

# Development-only admin media storage (see admin_api/local_media.py).
if settings.ADMIN_MEDIA_LOCAL:
    from admin_api.local_media import urlpatterns as local_media_urls

    urlpatterns += local_media_urls
