import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django_otp.admin import OTPAdminAuthenticationForm, OTPAdminSite
from django_otp.plugins.otp_totp.models import TOTPDevice
from unfold.sites import UnfoldAdminSite

from .security import (
    clear_admin_login_failures,
    is_admin_login_locked,
    record_admin_login_failure,
)

logger = logging.getLogger(__name__)


class LockedOTPAdminAuthenticationForm(OTPAdminAuthenticationForm):
    def _auto_select_totp_device(self, identifier):
        # django-otp >= 1.7.5 requires an explicit device choice, but the
        # <select> is not usable in the Unfold login template. Each admin has
        # a single "admin-totp" device, so pick it automatically.
        # django-otp itself still verifies that the device belongs to the
        # authenticated user, so this cannot be used to borrow another
        # user's device.
        if self.cleaned_data.get("otp_device"):
            return

        identifier = str(identifier or "").strip()
        if not identifier:
            return

        User = get_user_model()
        user = (
            User.objects.filter(username__iexact=identifier).first()
            or User.objects.filter(email__iexact=identifier).first()
        )
        if user is None:
            return

        device = TOTPDevice.objects.filter(
            user=user,
            name="admin-totp",
            confirmed=True,
        ).first()
        if device is not None:
            self.cleaned_data["otp_device"] = device.persistent_id

    def clean(self):
        identifier = self.data.get(self.username_field, "")
        if is_admin_login_locked(identifier):
            logger.warning("Admin login attempt while locked out.")
            raise DjangoValidationError("Credenziali non valide.")

        self._auto_select_totp_device(identifier)

        try:
            result = super().clean()
        except DjangoValidationError:
            record_admin_login_failure(identifier)
            raise
        clear_admin_login_failures(identifier)
        return result


class OTPUnfoldAdminSite(OTPAdminSite, UnfoldAdminSite):
    login_form = LockedOTPAdminAuthenticationForm

    def has_permission(self, request):
        return (
            super().has_permission(request)
            and request.user.is_superuser
            and request.user.is_verified()
        )