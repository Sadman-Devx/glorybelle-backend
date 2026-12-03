"""
GLORYBELLE — Custom Middleware.

Public catalog responses (products, categories, search) are identical for every
visitor, so they are safe to compress and to let browsers / CDNs cache briefly.
Both middlewares are deliberately limited to those read-only GET endpoints:

* gzip is NOT enabled site-wide, because compressing pages that reflect secrets
  (CSRF tokens in admin/login HTML) is what the BREACH attack relies on.
* ``Cache-Control: public`` is never added to authenticated requests, responses
  that set cookies, or anything outside the public catalog.
"""
from django.middleware.gzip import GZipMiddleware
from django.utils.cache import patch_cache_control
from django.utils.deprecation import MiddlewareMixin

PUBLIC_CATALOG_PREFIXES = ("/api/products/", "/api/categories/", "/api/search/")
# Search results depend on free-text queries and are not worth shared caching.
CACHEABLE_PREFIXES = ("/api/products/", "/api/categories/")

# Browsers/CDNs may reuse a response for 60 s and serve a stale copy for a
# further 120 s while revalidating. Short on purpose: admin edits show up fast,
# and stock/price are re-checked server-side at cart and checkout anyway.
CATALOG_MAX_AGE = 60
CATALOG_STALE_WHILE_REVALIDATE = 120


class PublicCatalogGZipMiddleware(GZipMiddleware):
    """gzip for public catalog GET responses only."""

    def process_response(self, request, response):
        if request.method == "GET" and request.path_info.startswith(
            PUBLIC_CATALOG_PREFIXES
        ):
            return super().process_response(request, response)
        return response


class PublicCatalogCacheControlMiddleware(MiddlewareMixin):
    """Short public HTTP cache for anonymous catalog reads."""

    def process_response(self, request, response):
        if (
            request.method == "GET"
            and response.status_code == 200
            and request.path_info.startswith(CACHEABLE_PREFIXES)
            and not request.META.get("HTTP_AUTHORIZATION")
            and not response.cookies
            and not response.has_header("Cache-Control")
        ):
            patch_cache_control(
                response,
                public=True,
                max_age=CATALOG_MAX_AGE,
                stale_while_revalidate=CATALOG_STALE_WHILE_REVALIDATE,
            )
        return response
