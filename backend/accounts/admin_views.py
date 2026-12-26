from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from organizations.models import Membership

from . import services
from .admin_serializers import (
    AdminUserDetailSerializer,
    AdminUserFilterSerializer,
    AdminUserSerializer,
)
from .models import User


def decision_schema(summary):
    return extend_schema(
        summary=summary,
        request=None,
        responses={
            200: AdminUserDetailSerializer,
            409: OpenApiResponse(
                description="Decyzja nie pasuje do stanu konta albo dotyczy własnego konta "
                "lub konta superużytkownika."
            ),
        },
    )


@extend_schema_view(
    list=extend_schema(
        summary="Lista kont z wyszukiwaniem po e-mailu, imieniu i nazwisku",
        parameters=[AdminUserFilterSerializer],
    ),
    retrieve=extend_schema(summary="Jedno konto z organizacjami, które prowadzi"),
)
@extend_schema(tags=["użytkownicy"])
class AdminUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Konta użytkowników. Widzi je i zmienia tylko administrator."""

    # Bez kont usuniętych, czyli anonimowych: nie ma w nich o czym decydować.
    queryset = User.objects.filter(deleted_at=None)
    serializer_class = AdminUserDetailSerializer
    permission_classes = [IsAdminUser]
    lookup_value_regex = "[0-9]+"
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["email", "first_name", "last_name"]
    ordering_fields = ["email", "date_joined"]
    ordering = ["email"]

    def get_serializer_class(self):
        return AdminUserSerializer if self.action == "list" else super().get_serializer_class()

    def get_queryset(self):
        users = super().get_queryset()
        if self.action != "list":
            return users
        params = AdminUserFilterSerializer(data=self.request.query_params.dict())
        params.is_valid(raise_exception=True)
        filters = params.validated_data
        if "blocked" in filters:
            users = users.filter(is_active=not filters["blocked"])
        if filters.get("role") == "administrator":
            users = users.filter(is_staff=True)
        if filters.get("role") == "organizer":
            users = users.filter(pk__in=Membership.objects.values("user"))
        if "organization" in filters:
            users = users.filter(organizations=filters["organization"])
        return users

    @decision_schema("Blokada konta; odcina dostęp od razu")
    @action(detail=True, methods=["post"])
    def block(self, request, pk):
        return self._decide(services.block)

    @decision_schema("Odblokowanie konta; użytkownik loguje się od nowa")
    @action(detail=True, methods=["post"])
    def unblock(self, request, pk):
        return self._decide(services.unblock)

    @decision_schema("Nadanie roli administratora")
    @action(detail=True, methods=["post"], url_path="grant-admin")
    def grant_admin(self, request, pk):
        return self._decide(services.grant_admin)

    @decision_schema("Odebranie roli administratora")
    @action(detail=True, methods=["post"], url_path="revoke-admin")
    def revoke_admin(self, request, pk):
        return self._decide(services.revoke_admin)

    def _decide(self, decision):
        user = decision(self.request.user, self.get_object())
        return Response(self.get_serializer(user).data)
