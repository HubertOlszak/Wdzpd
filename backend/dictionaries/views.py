from django.db import transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets

from core.permissions import IsAdminOrReadOnly

from . import services
from .models import Category, Skill
from .serializers import CategorySerializer, SkillSerializer

DESTROY_RESPONSES = {
    204: None,
    409: OpenApiResponse(description="Pozycja jest używana w akcji albo w profilu."),
}


class DictionaryViewSet(viewsets.ModelViewSet):
    """Wspólne reguły słowników: czytają wszyscy, zmienia tylko administrator."""

    permission_classes = [IsAdminOrReadOnly]
    lookup_value_regex = "[0-9]+"

    def get_queryset(self):
        queryset = super().get_queryset()
        return queryset.select_for_update() if self.action == "destroy" else queryset

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, entry):
        services.delete(entry)


@extend_schema_view(
    list=extend_schema(summary="Lista umiejętności"),
    retrieve=extend_schema(summary="Jedna umiejętność"),
    create=extend_schema(summary="Dodanie umiejętności (administrator)"),
    update=extend_schema(summary="Zmiana umiejętności (administrator)"),
    partial_update=extend_schema(summary="Częściowa zmiana umiejętności (administrator)"),
    destroy=extend_schema(
        summary="Usunięcie nieużywanej umiejętności (administrator)", responses=DESTROY_RESPONSES
    ),
)
@extend_schema(tags=["słowniki"])
class SkillViewSet(DictionaryViewSet):
    """Słownik umiejętności. Czytają go wszyscy, zmienia tylko administrator."""

    queryset = Skill.objects.all()
    serializer_class = SkillSerializer


@extend_schema_view(
    list=extend_schema(summary="Lista rodzajów wolontariatu"),
    retrieve=extend_schema(summary="Jeden rodzaj wolontariatu"),
    create=extend_schema(summary="Dodanie rodzaju wolontariatu (administrator)"),
    update=extend_schema(summary="Zmiana rodzaju wolontariatu (administrator)"),
    partial_update=extend_schema(summary="Częściowa zmiana rodzaju wolontariatu (administrator)"),
    destroy=extend_schema(
        summary="Usunięcie nieużywanego rodzaju wolontariatu (administrator)",
        responses=DESTROY_RESPONSES,
    ),
)
@extend_schema(tags=["słowniki"])
class CategoryViewSet(DictionaryViewSet):
    """Słownik rodzajów wolontariatu. Czytają go wszyscy, zmienia tylko administrator."""

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
