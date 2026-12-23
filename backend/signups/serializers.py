from django.contrib.auth import get_user_model
from rest_framework import serializers

from dictionaries.serializers import SkillSerializer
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


class SignupVolunteerSerializer(serializers.ModelSerializer):
    """Dane wolontariusza dla organizatora. Imię i nazwisko nie są w koncie wymagane, dlatego
    jest też e-mail."""

    skills = SkillSerializer(many=True)

    class Meta:
        model = get_user_model()
        fields = ["id", "first_name", "last_name", "email", "skills"]
        read_only_fields = fields


class EventSignupSerializer(serializers.ModelSerializer):
    """Zgłoszenie widziane przez organizatora: z wolontariuszem zamiast akcji."""

    volunteer = SignupVolunteerSerializer()
    waitlist_position = serializers.IntegerField(
        allow_null=True, help_text="Miejsce na liście rezerwowej od 1; poza nią null."
    )

    class Meta:
        model = Signup
        fields = [
            "id",
            "volunteer",
            "status",
            "waitlist_position",
            "comment",
            "created_at",
            "decided_at",
        ]
        read_only_fields = fields


class DecisionSerializer(serializers.Serializer):
    comment = serializers.CharField(
        max_length=2000,
        required=False,
        allow_blank=True,
        default="",
        help_text="Komentarz, który zobaczy wolontariusz.",
    )


class SignupCreateSerializer(serializers.Serializer):
    event = serializers.PrimaryKeyRelatedField(queryset=Event.objects.public())
    accept_collisions = serializers.BooleanField(
        default=False,
        help_text="Zapis mimo innej akcji w tym samym czasie. Bez zgody zapis kończy się 409.",
    )


class EventSignupFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Signup.Status.choices, required=False)


class SignupFilterSerializer(EventSignupFilterSerializer):
    event = serializers.IntegerField(required=False, help_text="Id akcji.")


class SignupConflictSerializer(serializers.Serializer):
    """Odpowiedź 409. Pole `collisions` jest tylko przy kolizji terminów."""

    detail = serializers.CharField()
    collisions = SignupEventSerializer(source="events", many=True, required=False)
