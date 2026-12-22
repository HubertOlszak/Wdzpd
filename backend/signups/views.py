from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import services
from .models import Signup
from .serializers import (
    SignupConflictSerializer,
    SignupCreateSerializer,
    SignupFilterSerializer,
    SignupSerializer,
)


@extend_schema_view(
    list=extend_schema(
        summary="Moje zgłoszenia, od najnowszego", parameters=[SignupFilterSerializer]
    ),
    retrieve=extend_schema(summary="Jedno z moich zgłoszeń"),
)
@extend_schema(tags=["zapisy"])
class SignupViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Zgłoszenia zalogowanego użytkownika. Cudzych tu nie widać."""

    queryset = Signup.objects.all()
    serializer_class = SignupSerializer
    permission_classes = [IsAuthenticated]
    lookup_value_regex = "[0-9]+"

    def get_queryset(self):
        signups = (
            Signup.objects.filter(volunteer=self.request.user.pk)
            .select_related("event__organization")
            .with_waitlist_position()
            .order_by("-created_at", "-id")
        )
        if self.action == "list":
            params = SignupFilterSerializer(data=self.request.query_params.dict())
            params.is_valid(raise_exception=True)
            signups = signups.filter(**params.validated_data)
        return signups

    @extend_schema(
        summary="Zapis na akcję; bez wolnego miejsca na listę rezerwową",
        request=SignupCreateSerializer,
        responses={
            201: SignupSerializer,
            409: OpenApiResponse(
                SignupConflictSerializer,
                description="Podwójny zapis, zamknięte zapisy albo kolizja terminów.",
            ),
        },
    )
    def create(self, request):
        form = SignupCreateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            signup = services.sign_up(request.user, **form.validated_data)
        except services.Collision as collision:
            data = SignupConflictSerializer(collision, context=self.get_serializer_context()).data
            return Response(data, status=collision.status_code)
        return self._signup_response(signup, status.HTTP_201_CREATED)

    @extend_schema(
        summary="Wycofanie zgłoszenia, do rozpoczęcia akcji",
        request=None,
        responses={
            200: SignupSerializer,
            409: OpenApiResponse(
                description="Zgłoszenie jest już zamknięte albo akcja się zaczęła."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk):
        signup = self.get_object()
        services.withdraw(signup)
        return self._signup_response(signup)

    def _signup_response(self, signup, status_code=status.HTTP_200_OK):
        # Odczyt od nowa, bo miejsce na liście rezerwowej liczy baza.
        signup = self.get_queryset().get(pk=signup.pk)
        return Response(self.get_serializer(signup).data, status=status_code)
