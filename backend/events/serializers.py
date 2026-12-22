from django.utils import timezone
from rest_framework import serializers

from core.serializers import PointSerializer
from dictionaries.serializers import CategorySerializer, SkillSerializer
from organizations.models import Organization

from .models import Event


class EventOrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "logo"]


class EventSerializer(serializers.ModelSerializer):
    """Akcja w odpowiedziach: z nazwami, żeby frontend nie dopytywał o słowniki i organizację."""

    organization = EventOrganizationSerializer()
    category = CategorySerializer()
    required_skills = SkillSerializer(many=True)
    location = PointSerializer(allow_null=True)
    free_places = serializers.IntegerField(
        help_text="Limit pomniejszony o zatwierdzone zgłoszenia."
    )
    waitlist_count = serializers.IntegerField(
        help_text="Osoby na liście rezerwowej. Jeśli ktoś czeka, nowe zgłoszenie idzie za nim."
    )

    class Meta:
        model = Event
        fields = [
            "id",
            "organization",
            "title",
            "description",
            "category",
            "required_skills",
            "address",
            "city",
            "location",
            "starts_at",
            "ends_at",
            "capacity",
            "free_places",
            "waitlist_count",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class EventUpdateSerializer(serializers.ModelSerializer):
    """Pola, które ustawia organizator; słowniki przez id. Odpowiedź ma postać EventSerializer."""

    location = PointSerializer(
        allow_null=True,
        required=False,
        help_text="Punkt na mapie. Zmiana adresu bez nowego punktu usuwa stary.",
    )

    class Meta:
        model = Event
        fields = [
            "title",
            "description",
            "category",
            "required_skills",
            "address",
            "city",
            "location",
            "starts_at",
            "ends_at",
            "capacity",
        ]
        extra_kwargs = {"capacity": {"min_value": 1}}

    def validate(self, attrs):
        current_start = getattr(self.instance, "starts_at", None)
        starts_at = attrs.get("starts_at", current_start)
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        # Niezmieniony początek może być w przeszłości, np. przy przedłużeniu trwającej akcji.
        if starts_at != current_start and starts_at <= timezone.now():
            raise serializers.ValidationError({"starts_at": ["Ten termin już minął."]})
        if ends_at <= starts_at:
            raise serializers.ValidationError(
                {"ends_at": ["Akcja musi się kończyć po rozpoczęciu."]}
            )
        return attrs

    def to_representation(self, event):
        # Odczyt od nowa, bo liczby zgłoszeń liczy baza, a wyższy limit zmienia listę rezerwową.
        event = Event.objects.for_display().get(pk=event.pk)
        return EventSerializer(event, context=self.context).data


class EventCreateSerializer(EventUpdateSerializer):
    class Meta(EventUpdateSerializer.Meta):
        fields = ["organization", *EventUpdateSerializer.Meta.fields]

    def validate_organization(self, organization):
        if not organization.membership_set.filter(user=self.context["request"].user).exists():
            raise serializers.ValidationError("Nie jesteś organizatorem tej organizacji.")
        if not organization.can_publish:
            raise serializers.ValidationError(
                "Akcje tworzy tylko zatwierdzona i niezablokowana organizacja."
            )
        return organization


class MyEventsFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Event.Status.choices, required=False)
    organization = serializers.IntegerField(required=False, help_text="Id organizacji.")
