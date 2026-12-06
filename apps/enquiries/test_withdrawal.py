"""Online withdrawal function and seller details / terms content."""
import pytest
from django.core import mail
from django.core.cache import cache
from django.contrib.auth.models import Group, User
from rest_framework.test import APIClient

from apps.enquiries.models import Enquiry

URL = "/api/withdrawal/"
DATA = {"name": "Anna Rossi", "order_number": "GB-123", "email": "anna@example.test", "confirm": True}


@pytest.fixture(autouse=True)
def _fresh_throttle():
    cache.clear()
    yield
    cache.clear()


def manager():
    user = User.objects.create_user(username="m", is_staff=True)
    user.groups.add(Group.objects.get_or_create(name="Manager")[0])
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_guest_withdrawal_is_saved_and_acknowledged():
    response = APIClient().post(URL, DATA, format="json")
    assert response.status_code == 201 and response.data["receipt_sent"] is True
    enquiry = Enquiry.objects.get()
    assert (enquiry.topic, enquiry.order_reference, enquiry.status) == ("recesso", "GB-123", "new")
    assert enquiry.ack_sent_at is not None
    receipt = mail.outbox[0]
    assert receipt.to == ["anna@example.test"]
    assert "GB-123" in receipt.body and "tutto l'ordine" in receipt.body
    assert "ora italiana" in receipt.body
    assert len(mail.outbox) == 2
    detail = manager().get(f"/api/admin/enquiries/{enquiry.pk}/")
    assert detail.data["order_reference"] == "GB-123" and detail.data["ack_sent_at"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad", [{"confirm": False}, {"email": "x"}, {"order_number": "<b></b>"}, {"name": ""}]
)
def test_incomplete_declaration_is_not_saved(bad):
    assert APIClient().post(URL, {**DATA, **bad}, format="json").status_code == 400
    assert not Enquiry.objects.exists() and not mail.outbox


@pytest.mark.django_db
def test_mail_failure_keeps_the_declaration(monkeypatch):
    def fail(_enquiry):
        raise OSError("smtp down")

    monkeypatch.setattr("apps.enquiries.views.send_withdrawal_receipt", fail)
    response = APIClient().post(URL, DATA, format="json")
    assert response.status_code == 201 and response.data["receipt_sent"] is False
    assert Enquiry.objects.get().ack_sent_at is None


@pytest.mark.django_db
def test_contact_form_cannot_create_a_withdrawal():
    payload = {"name": "A", "email": "a@example.test", "topic": "recesso", "message": "x"}
    assert APIClient().post("/api/enquiries/", payload, format="json").status_code == 400


@pytest.mark.django_db
def test_seller_details_and_terms_are_blank_until_saved():
    public = APIClient()
    settings = public.get("/api/site-content/settings/").data
    assert settings["vat_number"] == "" and settings["legal_name"] == ""
    assert public.get("/api/site-content/terms/").data == {"body": "", "updated_at": None}
    client = manager()
    saved = client.put("/api/admin/content/terms/", {"body": "## Titolo\n\nTesto"}, format="json")
    assert saved.status_code == 200 and saved.data["updated_at"]
    assert public.get("/api/site-content/terms/").data["body"].startswith("## Titolo")
    assert APIClient().put("/api/admin/content/terms/", {"body": "x"}, format="json").status_code == 401
