"""Admin-editable contact details, announcement bar and About page."""
import pytest
from django.contrib.auth.models import Group, User
from rest_framework.test import APIClient

from apps.catalog.models import MediaAsset
from apps.site_content.models import AboutPage, SiteSettings

SETTINGS_URL = "/api/admin/content/settings/"
ABOUT_URL = "/api/admin/content/about/"
SETTINGS = {
    "contact_email": "ciao@example.test",
    "contact_phone": "+39 06 000 000",
    "contact_hours": "Lun - Ven",
    "whatsapp_number": "+39 333 123 4567",
    "announcements": ["Uno", "Due"],
    "legal_name": "Esempio S.r.l.",
    "registered_address": "Via di Prova 1, Roma",
    "vat_number": "IT00000000000",
    "rea_number": "RM-000000",
    "share_capital": "",
    "pec": "esempio@pec.example.test",
    "return_address": "",
}


def client_for(group):
    user = User.objects.create_user(username=group, is_staff=True)
    user.groups.add(Group.objects.get_or_create(name=group)[0])
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_defaults_are_blank_and_reading_writes_nothing():
    public = APIClient().get("/api/site-content/settings/")
    assert public.status_code == 200
    assert public.data["announcements"] == [] and public.data["contact_phone"] == ""
    about = APIClient().get("/api/site-content/about/")
    assert about.data["title"] == "" and about.data["image_url"] == ""
    assert not SiteSettings.objects.exists() and not AboutPage.objects.exists()


@pytest.mark.django_db
def test_only_managers_can_save_settings():
    assert APIClient().put(SETTINGS_URL, SETTINGS, format="json").status_code == 401
    assert client_for("Viewer").put(SETTINGS_URL, SETTINGS, format="json").status_code == 403
    manager = client_for("Manager")
    assert manager.put(SETTINGS_URL, SETTINGS, format="json").status_code == 200
    assert APIClient().get("/api/site-content/settings/").data == SETTINGS


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad",
    [
        {"contact_email": "no"},
        {"contact_phone": "javascript:x"},
        {"whatsapp_number": "333 1234567"},
        {"whatsapp_number": "+39 abc"},
        {"announcements": ["x"] * 6},
        {"announcements": ["x" * 121]},
    ],
)
def test_invalid_settings_are_rejected(bad):
    response = client_for("Manager").put(SETTINGS_URL, {**SETTINGS, **bad}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_about_page_with_image_protects_the_asset(settings):
    settings.ADMIN_MEDIA_PUBLIC_BASE_URL = "https://cdn.example.test"
    asset = MediaAsset.objects.create(
        object_key_400="a-400", object_key_800="a-800", object_key_1600="a-1600",
        original_size_bytes=1, width=1, height=1,
    )
    manager = client_for("Manager")
    payload = {
        "title": "Noi", "lead": "", "story": "Uno\n\nDue",
        "values": [{"title": "A", "text": "B"}], "image_asset_id": asset.pk,
    }
    saved = manager.put(ABOUT_URL, payload, format="json")
    assert saved.status_code == 200, saved.data
    public = APIClient().get("/api/site-content/about/").data
    assert public["image_url"] == "https://cdn.example.test/a-1600"
    assert public["values"] == [{"title": "A", "text": "B"}]
    assert manager.delete(f"/api/admin/media/{asset.pk}/").status_code == 409
    cleared = manager.put(ABOUT_URL, {**payload, "image_asset_id": None}, format="json")
    assert cleared.status_code == 200 and cleared.data["image"] is None
