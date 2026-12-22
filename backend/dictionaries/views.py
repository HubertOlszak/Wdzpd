from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import AllowAny

from core.permissions import IsAdminOrReadOnly

from .models import Category, Skill
from .serializers import CategorySerializer, SkillSerializer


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


@extend_schema_view(
    list=extend_schema(summary="Lista rodzajów wolontariatu"),
    retrieve=extend_schema(summary="Jeden rodzaj wolontariatu"),
)
@extend_schema(tags=["słowniki"])
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Słownik rodzajów wolontariatu. Administrator zmienia go na razie w panelu admina (#23)."""

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
