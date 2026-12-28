from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from events.models import Event

from . import services
from .serializers import RecommendationSerializer


@extend_schema(tags=["rekomendacje"], summary="Akcje polecane mi, od najlepiej dopasowanej")
class RecommendationsView(generics.ListAPIView):
    """Przyszłe akcje z wolnymi miejscami, na które użytkownik nie jest zapisany, dobrane według
    profilu i wcześniejszych akcji. Gdy nic nie pasuje, najbliższe akcje bez powodów."""

    queryset = Event.objects.all()
    serializer_class = RecommendationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return services.recommend(self.request.user)
