import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .emails import (
    send_shop_notification,
    send_withdrawal_notification,
    send_withdrawal_receipt,
)
from .models import Enquiry
from .serializers import EnquiryCreateSerializer, WithdrawalSerializer
from .throttling import EnquiryCreateRateThrottle, WithdrawalRateThrottle

logger = logging.getLogger(__name__)


class EnquiryCreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [EnquiryCreateRateThrottle]
    serializer_class = EnquiryCreateSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        honeypot = data.pop("website", "")
        if not honeypot:
            enquiry = Enquiry.objects.create(**data)
            send_shop_notification(enquiry)

        return Response(
            {
                "message": (
                    "Grazie per aver contattato GLORYBELLE. "
                    "La richiesta è stata ricevuta."
                )
            },
            status=status.HTTP_201_CREATED,
        )


class WithdrawalCreateView(APIView):
    """Online withdrawal function. Open to guests; the order is not looked up here,
    so the endpoint reveals nothing and never rejects a declaration."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [WithdrawalRateThrottle]
    serializer_class = WithdrawalSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("website"):  # honeypot
            return Response({"reference": None}, status=status.HTTP_201_CREATED)

        declaration = f"Dichiaro di recedere dal contratto relativo all'ordine {data['order_number']}."
        items = data.get("items") or "tutto l'ordine"
        enquiry = Enquiry.objects.create(
            name=data["name"],
            email=data["email"],
            topic="recesso",
            order_reference=data["order_number"],
            message=f"{declaration}\nArticoli: {items}",
        )
        # The declaration is saved: a mail problem must not make it look unsent.
        try:
            send_withdrawal_receipt(enquiry)
        except Exception:
            logger.exception("Withdrawal receipt not sent (request %s)", enquiry.pk)
        else:
            enquiry.ack_sent_at = timezone.now()
            enquiry.save(update_fields=["ack_sent_at", "updated_at"])
        try:
            send_withdrawal_notification(enquiry)
        except Exception:
            logger.exception("Withdrawal notification not sent (request %s)", enquiry.pk)

        return Response(
            {
                "reference": enquiry.pk,
                "submitted_at": enquiry.created_at,
                "message": enquiry.message,
                "receipt_sent": enquiry.ack_sent_at is not None,
            },
            status=status.HTTP_201_CREATED,
        )
