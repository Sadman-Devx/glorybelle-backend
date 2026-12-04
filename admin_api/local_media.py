"""
Local-disk stand-in for the admin media bucket — DEVELOPMENT ONLY.

Enabled by ``ADMIN_MEDIA_LOCAL`` (config/settings/local.py, only when no S3
bucket is configured). It offers the few boto3 calls used by media_views, so the
upload flow (presign -> PUT -> register) is the same as in production.
"""
import io
from pathlib import Path

from botocore.exceptions import ClientError
from django.conf import settings
from django.core import signing
from django.http import FileResponse, Http404, HttpResponse
from django.urls import path
from django.utils._os import safe_join
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

SALT = "admin_api.local_media"


def _path(key):
    return Path(safe_join(str(settings.ADMIN_MEDIA_LOCAL_ROOT), key))


def _missing(operation):
    return ClientError({"Error": {"Code": "404"}}, operation)


class LocalMediaClient:
    def generate_presigned_url(self, operation, Params, ExpiresIn):
        token = signing.dumps(
            {
                "key": Params["Key"],
                "type": Params["ContentType"],
                "size": Params["ContentLength"],
            },
            salt=SALT,
        )
        base = settings.ADMIN_MEDIA_PUBLIC_BASE_URL.rstrip("/")
        return f"{base}/_upload/{token}"

    def head_object(self, Bucket, Key):
        target = _path(Key)
        if not target.is_file():
            raise _missing("HeadObject")
        return {"ContentLength": target.stat().st_size}

    def get_object(self, Bucket, Key):
        target = _path(Key)
        if not target.is_file():
            raise _missing("GetObject")
        return {"Body": io.BytesIO(target.read_bytes())}

    def put_object(self, Bucket, Key, Body, **kwargs):
        target = _path(Key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Body)

    def delete_objects(self, Bucket, Delete):
        for item in Delete["Objects"]:
            _path(item["Key"]).unlink(missing_ok=True)
        return {}


@csrf_exempt
@require_http_methods(["PUT"])
def upload(request, token):
    """Receives the file bytes. The signed, expiring token is the permission."""
    try:
        data = signing.loads(token, salt=SALT, max_age=settings.ADMIN_MEDIA_PRESIGN_TTL)
    except signing.BadSignature:
        return HttpResponse(status=403)
    if request.content_type != data["type"]:
        return HttpResponse(status=400)
    # read() instead of .body: photos are larger than DATA_UPLOAD_MAX_MEMORY_SIZE.
    body = request.read(data["size"] + 1)
    if len(body) != data["size"]:
        return HttpResponse(status=400)
    LocalMediaClient().put_object(Bucket="", Key=data["key"], Body=body)
    return HttpResponse(status=200)


@require_GET
def serve(request, name):
    """Public renditions only (never the unprocessed staging uploads)."""
    target = _path(f"catalog/{name}")
    if target.suffix != ".webp" or not target.is_file():
        raise Http404
    return FileResponse(target.open("rb"), content_type="image/webp")


urlpatterns = [
    path("local-media/_upload/<str:token>", upload, name="local-media-upload"),
    path("local-media/catalog/<path:name>", serve, name="local-media-file"),
]
