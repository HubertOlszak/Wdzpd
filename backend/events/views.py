from django.db import transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import services
from .models import Event
from .permissions import IsEventOrganizer
from .serializers import (
    EventCreateSerializer,
    EventSerializer,
    EventUpdateSerializer,
    MyEventsFilterSerializer,
)

CONFLICT = {409: OpenApiResponse(description="Operacja nie pasuje do statusu akcji.")}


@extend_schema_view(
    list=extend_schema(summary="Lista opublikowanych akcji, od najbliższej"),
    retrieve=extend_schema(summary="Szczegóły akcji"),
    create=extend_schema(
        summary="Nowa akcja jako szkic (organizator)", responses={201: EventSerializer}
    ),
    partial_update=extend_schema(
        summary="Zmiana akcji (organizator)", responses={200: EventSerializer} | CONFLICT
    ),
    destroy=extend_schema(
        summary="Usunięcie szkicu (organizator)", responses={204: None} | CONFLICT
    ),
)
@extend_schema(tags=["akcje"])
class EventViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Opublikowane akcje widzą wszyscy, także goście. Szkice i akcje zablokowanej organizacji
    widzą tylko jej organizatorzy i administrator."""

    queryset = Event.objects.all()
    serializer_class = EventSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    lookup_value_regex = "[0-9]+"

    # Zmieniają istniejącą akcję: tylko organizator, w transakcji i z blokadą wiersza.
    changing_actions = {"partial_update", "destroy", "publish", "cancel"}

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        if self.action in self.changing_actions:
            return [IsAuthenticated(), IsEventOrganizer()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "create":
            return EventCreateSerializer
        if self.action == "partial_update":
            return EventUpdateSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        user = self.request.user
        events = Event.objects.select_related("organization", "category").prefetch_related(
            "required_skills"
        )
        if self.action == "list":
            return events.current()
        if self.action == "mine":
            return self._my_events(events.filter(organization__members=user.pk))
        events = events.visible_to(user)
        if self.action in self.changing_actions:
            events = events.select_for_update(of=["self"])
        return events

    def _my_events(self, events):
        params = MyEventsFilterSerializer(data=self.request.query_params.dict())
        params.is_valid(raise_exception=True)
        return events.filter(**params.validated_data)

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        services.update(serializer.instance, serializer.validated_data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, event):
        services.delete(event)

    @extend_schema(
        summary="Akcje moich organizacji, w każdym statusie",
        parameters=[MyEventsFilterSerializer],
        responses=EventSerializer(many=True),
    )
    @action(detail=False)
    def mine(self, request):
        return self.list(request)

    @extend_schema(
        summary="Publikacja szkicu (organizator)",
        request=None,
        responses={200: EventSerializer} | CONFLICT,
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def publish(self, request, pk):
        event = self.get_object()
        services.publish(event)
        return Response(self.get_serializer(event).data)

    @extend_schema(
        summary="Anulowanie opublikowanej akcji (organizator)",
        request=None,
        responses={200: EventSerializer} | CONFLICT,
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cancel(self, request, pk):
        event = self.get_object()
        services.cancel(event)
        return Response(self.get_serializer(event).data)
