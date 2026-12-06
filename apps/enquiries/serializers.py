from django.utils.html import strip_tags
from rest_framework import serializers

from .models import Enquiry


class EnquiryCreateSerializer(serializers.ModelSerializer):
    website = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        max_length=254,
    )

    class Meta:
        model = Enquiry
        fields = (
            "name",
            "email",
            "topic",
            "message",
            "atelier_type",
            "website",
        )

    def validate_topic(self, value):
        if value == "recesso":
            raise serializers.ValidationError("Usa la pagina dedicata al recesso.")
        return value

    def validate_message(self, value):
        plain_text = strip_tags(value).strip()
        if not plain_text:
            raise serializers.ValidationError(
                "Il messaggio deve contenere del testo."
            )
        return plain_text

    def validate(self, attrs):
        if attrs.get("atelier_type") and attrs["topic"] != "atelier":
            raise serializers.ValidationError(
                {"atelier_type": "Questo campo è disponibile solo per le richieste Atelier."}
            )
        return attrs


class WithdrawalSerializer(serializers.Serializer):
    """The three things the law asks for (name, contract, where to confirm)."""

    name = serializers.CharField(max_length=150)
    order_number = serializers.CharField(max_length=60)
    email = serializers.EmailField()
    items = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    confirm = serializers.BooleanField()
    website = serializers.CharField(required=False, allow_blank=True, write_only=True, max_length=254)

    def validate(self, attrs):
        for field in ("name", "order_number", "items"):
            if field in attrs:
                attrs[field] = strip_tags(attrs[field]).strip()
        for field in ("name", "order_number"):
            if not attrs[field]:
                raise serializers.ValidationError({field: "Questo campo è obbligatorio."})
        # One line each: these end up in e-mail subjects and headers of the receipt.
        attrs["name"] = " ".join(attrs["name"].split())
        attrs["order_number"] = " ".join(attrs["order_number"].split())
        if not attrs["confirm"]:
            raise serializers.ValidationError({"confirm": "Conferma il recesso per inviarlo."})
        return attrs
