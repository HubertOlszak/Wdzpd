from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from core.permissions import IsAdminOrReadOnly

from .models import Skill
from .serializers import SkillSerializer


@extend_schema_view(
    list=extend_schema(summary="Lista umiejętności"),
    retrieve=extend_schema(summary="Jedna umiejętność"),
    create=extend_schema(summary="Dodanie umiejętności (administrator)"),
    update=extend_schema(summary="Zmiana umiejętności (administrator)"),
    partial_update=extend_schema(summary="Częściowa zmiana umiejętności (administrator)"),
    destroy=extend_schema(summary="Usunięcie umiejętności (administrator)"),
)
@extend_schema(tags=["słowniki"])
class SkillViewSet(viewsets.ModelViewSet):
    """Słownik umiejętności. Czytają go wszyscy, zmienia tylko administrator."""

    queryset = Skill.objects.all()
    serializer_class = SkillSerializer
    permission_classes = [IsAdminOrReadOnly]
