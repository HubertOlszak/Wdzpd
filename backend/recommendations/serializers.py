from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from events.serializers import EventSerializer

from .services import Reason, reasons_for


class RecommendationReasonSerializer(serializers.Serializer):
    code = serializers.ChoiceField(source="value", choices=Reason.choices)
    text = serializers.CharField(source="label", help_text="Gotowy tekst dla użytkownika.")


class RecommendationSerializer(serializers.Serializer):
    """Akcja w tej samej postaci co na liście akcji i powody jej polecenia."""

    event = EventSerializer(source="*")
    reasons = serializers.SerializerMethodField(
        help_text="Od najważniejszego. Pusta lista: nic nie pasuje do profilu, więc to po prostu "
        "najbliższe akcje."
    )

    @extend_schema_field(RecommendationReasonSerializer(many=True))
    def get_reasons(self, event):
        return RecommendationReasonSerializer(reasons_for(event), many=True).data
