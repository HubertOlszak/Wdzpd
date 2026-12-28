import logging

from django.conf import settings
from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok", "error"])
    version = serializers.CharField(help_text="Wdrożony commit; pusty poza serwerem.")


class HealthView(APIView):
    """Stan aplikacji dla Dockera, wdrożenia i monitoringu."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Stan aplikacji i połączenia z bazą",
        tags=["system"],
        responses={200: HealthSerializer, 503: HealthSerializer},
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except DatabaseError:
            # Szczegóły tylko w logach, bo endpoint jest publiczny.
            logger.exception("Health check: baza danych nie odpowiada")
            return Response(
                {"status": "error", "version": settings.APP_VERSION},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok", "version": settings.APP_VERSION})
