"""Admin order endpoints accept the order NUMBER (what the admin UI shows) as well as the numeric id."""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from admin_api.test_orders import admin_users, make_order  # noqa: F401  (fixture re-use)

pytestmark = pytest.mark.django_db


def client_for(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.mark.parametrize("suffix", ["", "history/", "notes/"])
def test_read_routes_work_with_number_and_with_id(admin_users, suffix):
    order = make_order()
    c = client_for(admin_users["viewer"])
    by_id = c.get(f"/api/admin/orders/{order.pk}/{suffix}")
    by_number = c.get(f"/api/admin/orders/{order.order_number}/{suffix}")
    assert by_id.status_code == by_number.status_code == 200
    assert by_id.json() == by_number.json()


def test_detail_by_number_returns_the_right_order(admin_users):
    a, b = make_order(), make_order()
    r = client_for(admin_users["manager"]).get(f"/api/admin/orders/{b.order_number}/")
    assert r.json()["id"] == b.pk and r.json()["number"] == b.order_number != a.order_number


def test_unknown_number_is_a_plain_404(admin_users):
    c = client_for(admin_users["manager"])
    assert c.get("/api/admin/orders/GB-DOES-NOT-EXIST/").status_code == 404
    assert c.get("/api/admin/orders/999999/").status_code == 404


def test_write_routes_work_by_number(admin_users):
    order = make_order(status="paid")
    c = client_for(admin_users["manager"])
    r = c.post(f"/api/admin/orders/{order.order_number}/transition/", {"status": "processing"}, format="json")
    assert r.status_code == 200, r.content
    r = c.post(f"/api/admin/orders/{order.order_number}/notes/", {"body": "nota interna"}, format="json")
    assert r.status_code == 201
    order.refresh_from_db()
    assert order.status == "processing" and order.admin_notes.count() == 1


def test_cancel_and_archive_by_number(admin_users):
    pending, shipped = make_order(status="pending"), make_order(status="delivered")
    c = client_for(admin_users["manager"])
    assert c.post(f"/api/admin/orders/{pending.order_number}/cancel/", {"reason": "cliente"}, format="json").status_code == 200
    assert c.post(f"/api/admin/orders/{shipped.order_number}/archive/", {"reason": "chiuso"}, format="json").status_code == 200


def test_permissions_still_apply_through_the_number_route(admin_users):
    order = make_order()
    url = f"/api/admin/orders/{order.order_number}/"
    assert APIClient().get(url).status_code == 401
    assert client_for(admin_users["customer"]).get(url).status_code == 403
    viewer = client_for(admin_users["viewer"])
    assert viewer.post(f"{url}transition/", {"status": "processing"}, format="json").status_code == 403


def test_reverse_still_builds_numeric_urls(admin_users):
    order = make_order()
    assert reverse("admin_api:order-detail", kwargs={"pk": order.pk}).endswith(f"/orders/{order.pk}/")


@pytest.mark.parametrize("bad", ["../etc", "a b", "x" * 80, "GB-1;DROP", "ordini"])
def test_odd_references_never_500(admin_users, bad):
    r = client_for(admin_users["manager"]).get(f"/api/admin/orders/{bad}/")
    assert r.status_code in (404, 301, 308, 400)
