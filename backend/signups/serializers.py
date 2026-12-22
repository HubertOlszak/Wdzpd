from rest_framework import serializers

from events.models import Event
from events.serializers import EventOrganizationSerializer

from .models import Signup


class SignupEventSerializer(serializers.ModelSerializer):
    """Skrót akcji, żeby lista zgłoszeń nie wymagała pobierania każdej osobno."""

    organization = EventOrganizationSerializer()

    class Meta:
        model = Event
        fields = ["id", "title", "organization", "city", "starts_at", "ends_at", "status"]
        read_only_fields = fields


class SignupSerializer(serializers.ModelSerializer):
    event = SignupEventSerializer()
    waitlist_position = serializers.IntegerField(
        allow_null=True, help_text="Miejsce na liście rezerwowej od 1; poza nią null."
    )

    class Meta:
        model = Signup
        fields = [
            "id",
            "event",
            "status",
            "waitlist_position",
            "comment",
            "created_at",
            "decided_at",
        ]
        read_only_fields = fields


class SignupCreateSerializer(serializers.Serializer):
    event = serializers.PrimaryKeyRelatedField(queryset=Event.objects.public())
    accept_collisions = serializers.BooleanField(
        default=False,
        help_text="Zapis mimo innej akcji w tym samym czasie. Bez zgody zapis kończy się 409.",
    )


class SignupFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Signup.Status.choices, required=False)
    event = serializers.IntegerField(required=False, help_text="Id akcji.")


class SignupConflictSerializer(serializers.Serializer):
    """Odpowiedź 409. Pole `collisions` jest tylko przy kolizji terminów."""

    detail = serializers.CharField()
    collisions = SignupEventSerializer(source="events", many=True, required=False)
