"""Uploads may only be decoded by the JPEG / PNG / WebP parsers."""
import io

import pytest
from PIL import Image
from rest_framework.exceptions import ValidationError

from admin_api.media_views import _process_image


def _image_bytes(fmt):
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.mark.parametrize("fmt, declared", [
    ("JPEG", "image/jpeg"),
    ("PNG", "image/png"),
    ("WEBP", "image/webp"),
])
def test_accepted_formats_are_processed(fmt, declared):
    variants, width, height = _process_image(_image_bytes(fmt), declared)
    assert set(variants) == {400, 800, 1600}
    assert (width, height) == (32, 32)


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF", "PPM"])
def test_other_formats_are_rejected_even_when_disguised(fmt):
    # Declared as PNG, but the bytes are another format: never handed to that decoder.
    with pytest.raises(ValidationError):
        _process_image(_image_bytes(fmt), "image/png")
