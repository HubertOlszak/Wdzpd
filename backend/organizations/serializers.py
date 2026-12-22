from rest_framework import serializers

from .models import Organization


class OrganizationSerializer(serializers.ModelSerializer):
    """Jeden opis dla wszystkich: obcy widzą tylko organizacje zatwierdzone i niezablokowane,
    więc pola decyzji nic im nie zdradzają."""

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "description",
            "logo",
            "email",
            "phone",
            "website",
            "address",
            "city",
            "nip",
            "krs",
            "status",
            "rejection_reason",
            "decided_at",
            "blocked_at",
            "created_at",
        ]
        read_only_fields = ["status", "rejection_reason", "decided_at", "blocked_at"]
        # null usuwa logo.
        extra_kwargs = {"logo": {"allow_null": True}}


class OrganizationFilterSerializer(serializers.Serializer):
    """Parametry listy, przydatne administratorowi, bo tylko on widzi wszystkie organizacje."""

    status = serializers.ChoiceField(
        choices=Organization.Status.choices,
        required=False,
        help_text="Kolejka do weryfikacji: `pending`.",
    )
    blocked = serializers.BooleanField(
        required=False, help_text="`true`: tylko zablokowane, `false`: tylko niezablokowane."
    )


class RejectionSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=2000, help_text="Uzasadnienie, które zobaczy organizacja."
    )
