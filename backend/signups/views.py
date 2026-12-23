from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from events.models import Event
from events.permissions import IsEventOrganizer

from . import services
from .models import Signup
from .permissions import IsSignupOrganizer
from .serializers import (
    DecisionSerializer,
    EventSignupFilterSerializer,
    EventSignupSerializer,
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
    """Zgłoszenia zalogowanego użytkownika. Cudze widzi i rozpatruje tylko organizator akcji."""

    queryset = Signup.objects.all()
    serializer_class = SignupSerializer
    permission_classes = [IsAuthenticated]
    lookup_value_regex = "[0-9]+"

    organizer_actions = {"approve", "reject"}

    def get_permissions(self):
        if self.action in self.organizer_actions:
            return [IsAuthenticated(), IsSignupOrganizer()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action in self.organizer_actions:
            return EventSignupSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if self.action in self.organizer_actions:
            return (
                Signup.objects.filter(event__organization__members=self.request.user.pk)
                .select_related("event__organization")
                .for_organizer()
            )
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

    @extend_schema(
        summary="Zatwierdzenie zgłoszenia (organizator)",
        request=DecisionSerializer,
        responses={
            200: EventSignupSerializer,
            409: OpenApiResponse(
                description="Komplet miejsc, zgłoszenie na liście rezerwowej albo już zamknięte, "
                "akcja anulowana lub zakończona."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def approve(self, request, pk):
        return self._decide(services.approve)

    @extend_schema(
        summary="Odrzucenie zgłoszenia (organizator)",
        request=DecisionSerializer,
        responses={
            200: EventSignupSerializer,
            409: OpenApiResponse(
                description="Zgłoszenie jest już zamknięte, akcja anulowana lub zakończona."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def reject(self, request, pk):
        return self._decide(services.reject)

    def _decide(self, decision):
        signup = self.get_object()
        form = DecisionSerializer(data=self.request.data)
        form.is_valid(raise_exception=True)
        decision(signup, **form.validated_data)
        return self._signup_response(signup)

    def _signup_response(self, signup, status_code=status.HTTP_200_OK):
        # Odczyt od nowa, bo miejsce na liście rezerwowej liczy baza.
        signup = self.get_queryset().get(pk=signup.pk)
        return Response(self.get_serializer(signup).data, status=status_code)


@extend_schema(
    tags=["zapisy"],
    summary="Zgłoszenia do akcji, w kolejności zapisu (organizator)",
    parameters=[EventSignupFilterSerializer],
)
class EventSignupsView(generics.ListAPIView):
    """Wszystkie zgłoszenia do jednej akcji, razem z listą rezerwową."""

    queryset = Signup.objects.all()
    serializer_class = EventSignupSerializer
    permission_classes = [IsAuthenticated, IsEventOrganizer]

    def get_queryset(self):
        events = Event.objects.visible_to(self.request.user).select_related("organization")
        event = get_object_or_404(events, pk=self.kwargs["event_id"])
        self.check_object_permissions(self.request, event)
        params = EventSignupFilterSerializer(data=self.request.query_params.dict())
        params.is_valid(raise_exception=True)
        return event.signups.filter(**params.validated_data).for_organizer()
