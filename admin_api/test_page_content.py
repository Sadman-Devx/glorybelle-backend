"""Admin-editable home craft section, Atelier page and Shipping page."""
import copy

import pytest
from django.contrib.auth.models import Group, User
from rest_framework.test import APIClient

from apps.catalog.models import MediaAsset
from apps.site_content.models import (
    AtelierPage,
    HomeCraftSection,
    ShippingPage,
    blank_atelier_steps,
    blank_atelier_types,
)

CRAFT = {"eyebrow": "A", "title": "B", "text": "C", "button_label": "D", "image_asset_id": None}
SHIPPING = {
    "title": "", "lead": "", "shipping_text": "Uno\n\nDue", "returns_text": "",
    "return_steps": ["Primo", "Secondo"], "custom_text": "", "warranty_text": "",
}


def atelier():
    data = {"title": "T", "lead": "", "types": blank_atelier_types(), "steps": blank_atelier_steps()}
    data["types"]["anelli"]["title"] = "Anello mio"
    data["steps"][3]["text"] = "Fine"
    return data


def client_for(group):
    user = User.objects.create_user(username=group, is_staff=True)
    user.groups.add(Group.objects.get_or_create(name=group)[0])
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_defaults_are_blank_and_reading_writes_nothing():
    public = APIClient()
    craft = public.get("/api/site-content/home-craft/")
    assert craft.status_code == 200 and craft.data["title"] == "" and craft.data["image_url"] == ""
    page = public.get("/api/site-content/atelier/")
    assert page.status_code == 200
    assert page.data["types"]["collane"]["title"] == "" and len(page.data["steps"]) == 4
    shipping = public.get("/api/site-content/shipping/")
    assert shipping.status_code == 200 and shipping.data["return_steps"] == []
    for model in (HomeCraftSection, AtelierPage, ShippingPage):
        assert not model.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path,payload", [("home-craft", CRAFT), ("atelier", atelier()), ("shipping", SHIPPING)]
)
def test_only_managers_can_save_and_public_cannot_write(path, payload):
    url = f"/api/admin/content/{path}/"
    assert APIClient().put(url, payload, format="json").status_code == 401
    assert client_for("Viewer").put(url, payload, format="json").status_code == 403
    manager = client_for("Manager")
    saved = manager.put(url, payload, format="json")
    assert saved.status_code == 200, saved.data
    public = APIClient().get(f"/api/site-content/{path}/").json()
    for key, value in payload.items():
        if key != "image_asset_id":
            assert public[key] == value
    assert APIClient().put(f"/api/site-content/{path}/", payload, format="json").status_code == 405


@pytest.mark.django_db
def test_invalid_page_content_is_rejected():
    manager = client_for("Manager")
    short = copy.deepcopy(atelier())
    short["steps"].pop()
    assert manager.put("/api/admin/content/atelier/", short, format="json").status_code == 400
    missing = copy.deepcopy(atelier())
    del missing["types"]["collane"]
    assert manager.put("/api/admin/content/atelier/", missing, format="json").status_code == 400
    many = {**SHIPPING, "return_steps": ["x"] * 7}
    assert manager.put("/api/admin/content/shipping/", many, format="json").status_code == 400
    long = {**CRAFT, "title": "x" * 121}
    assert manager.put("/api/admin/content/home-craft/", long, format="json").status_code == 400


@pytest.mark.django_db
def test_craft_image_is_public_and_protects_the_asset(settings):
    settings.ADMIN_MEDIA_PUBLIC_BASE_URL = "https://cdn.example.test"
    asset = MediaAsset.objects.create(
        object_key_400="c-400", object_key_800="c-800", object_key_1600="c-1600",
        original_size_bytes=1, width=1, height=1,
    )
    manager = client_for("Manager")
    url = "/api/admin/content/home-craft/"
    assert manager.put(url, {**CRAFT, "image_asset_id": asset.pk}, format="json").status_code == 200
    public = APIClient().get("/api/site-content/home-craft/").data
    assert public["image_url"] == "https://cdn.example.test/c-1600"
    assert manager.delete(f"/api/admin/media/{asset.pk}/").status_code == 409
    assert manager.put(url, CRAFT, format="json").data["image"] is None
