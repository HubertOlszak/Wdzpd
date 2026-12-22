from django.db import transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from . import services
from .models import Membership, Organization
from .permissions import IsOrganizer
from .serializers import (
    OrganizationFilterSerializer,
    OrganizationSerializer,
    RejectionSerializer,
)


def decision_schema(summary, request=None):
    return extend_schema(
        summary=summary,
        request=request,
        responses={
            200: OrganizationSerializer,
            409: OpenApiResponse(description="Decyzja nie pasuje do obecnego stanu organizacji."),
        },
    )


@extend_schema_view(
    list=extend_schema(
        summary="Lista organizacji (administrator widzi wszystkie)",
        parameters=[OrganizationFilterSerializer],
    ),
    retrieve=extend_schema(summary="Jedna organizacja"),
    create=extend_schema(summary="Zgłoszenie organizacji; zgłaszający zostaje organizatorem"),
    partial_update=extend_schema(
        summary="Zmiana profilu (organizator); odrzucona organizacja wraca do kolejki"
    ),
)
@extend_schema(tags=["organizacje"])
class OrganizationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Zatwierdzone organizacje widzą wszyscy, także goście. Organizator widzi też swoje
    oczekujące, odrzucone i zablokowane, a administrator wszystkie."""

    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]
    lookup_value_regex = "[0-9]+"
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "city"]
    ordering_fields = ["name", "created_at"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        if self.action == "partial_update":
            return [IsAuthenticated(), IsOrganizer()]
        return super().get_permissions()

    def get_queryset(self):
        user = self.request.user
        if self.action == "mine":
            return Organization.objects.filter(members=user.pk)
        if self.action == "list":
            return self._list_queryset(user)
        queryset = Organization.objects.visible_to(user)
        if self.action == "partial_update":
            # Bez blokady zapis profilu mógłby cofnąć równoczesną decyzję administratora.
            queryset = queryset.select_for_update()
        return queryset

    def _list_queryset(self, user):
        # Własne niezatwierdzone organizacje są tylko w /mine/, żeby lista publiczna była
        # dla organizatora taka sama jak dla innych.
        queryset = Organization.objects.all() if user.is_staff else Organization.objects.public()
        params = OrganizationFilterSerializer(data=self.request.query_params.dict())
        params.is_valid(raise_exception=True)
        if "status" in params.validated_data:
            queryset = queryset.filter(status=params.validated_data["status"])
        if "blocked" in params.validated_data:
            queryset = queryset.filter(blocked_at__isnull=not params.validated_data["blocked"])
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        organization = serializer.save()
        Membership.objects.create(organization=organization, user=self.request.user)

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        if serializer.instance.status == Organization.Status.REJECTED:
            # Uzasadnienie zostaje do następnej decyzji, żeby administrator wiedział, co poprawiono.
            serializer.save(status=Organization.Status.PENDING)
        else:
            serializer.save()

    @extend_schema(
        summary="Organizacje, w których jestem organizatorem",
        responses=OrganizationSerializer(many=True),
    )
    @action(detail=False)
    def mine(self, request):
        return self.list(request)

    @decision_schema("Zatwierdzenie organizacji (administrator)")
    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def approve(self, request, pk):
        return self._decision_response(services.approve(pk))

    @decision_schema("Odrzucenie z uzasadnieniem (administrator)", request=RejectionSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def reject(self, request, pk):
        rejection = RejectionSerializer(data=request.data)
        rejection.is_valid(raise_exception=True)
        return self._decision_response(services.reject(pk, rejection.validated_data["reason"]))

    @decision_schema("Blokada organizacji (administrator)")
    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def block(self, request, pk):
        return self._decision_response(services.block(pk))

    @decision_schema("Odblokowanie; wraca stan sprzed blokady (administrator)")
    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def unblock(self, request, pk):
        return self._decision_response(services.unblock(pk))

    def _decision_response(self, organization):
        return Response(self.get_serializer(organization).data)
