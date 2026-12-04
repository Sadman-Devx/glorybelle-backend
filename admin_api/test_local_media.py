"""Development disk storage: presign -> upload -> register -> public image."""
import io

import pytest
from django.test import RequestFactory
from PIL import Image

from admin_api import local_media


@pytest.fixture
def local(settings, tmp_path):
    settings.ADMIN_MEDIA_LOCAL = True
    settings.ADMIN_MEDIA_LOCAL_ROOT = tmp_path
    settings.ADMIN_MEDIA_PUBLIC_BASE_URL = "http://testserver/local-media"
    return local_media.LocalMediaClient()


def png():
    output = io.BytesIO()
    Image.new("RGB", (20, 20)).save(output, format="PNG")
    return output.getvalue()


def token_for(client, data):
    url = client.generate_presigned_url(
        "put_object",
        Params={"Key": "staging/abc", "ContentType": "image/png", "ContentLength": len(data)},
        ExpiresIn=300,
    )
    return url.rsplit("/", 1)[1]


def put(token, data, content_type="image/png"):
    request = RequestFactory().put("/x", data=data, content_type=content_type)
    return local_media.upload(request, token=token)


def test_signed_upload_is_stored(local):
    data = png()
    assert put(token_for(local, data), data).status_code == 200
    assert local.head_object(Bucket="", Key="staging/abc")["ContentLength"] == len(data)


def test_rejects_bad_token_type_and_size(local):
    data = png()
    token = token_for(local, data)
    assert put("forged", data).status_code == 403
    assert put(token, data, "image/jpeg").status_code == 400
    assert put(token, data + b"x").status_code == 400


def test_staging_files_are_not_public(local):
    data = png()
    put(token_for(local, data), data)
    with pytest.raises(local_media.Http404):
        local_media.serve(RequestFactory().get("/x"), name="../staging/abc")
