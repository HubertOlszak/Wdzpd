import secrets
from urllib.parse import urlencode

from allauth.account.models import EmailAddress
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.jwt_auth import set_jwt_cookies, unset_jwt_cookies
from dj_rest_auth.registration.serializers import SocialLoginSerializer
from dj_rest_auth.registration.views import SocialLoginView
from dj_rest_auth.utils import jwt_encode
from dj_rest_auth.views import PasswordChangeView as BasePasswordChangeView
from dj_rest_auth.views import UserDetailsView
from django.contrib.auth import get_user_model, logout
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.contrib.rest_auth import RestAuthDetailSerializer
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import generics, serializers, status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from . import services
from .export_serializers import UserExportSerializer
from .google import GoogleAdapter
from .serializers import UserDeleteSerializer, UserSerializer, UserUpdateSerializer


class GoogleLoginSerializer(SocialLoginSerializer):
    # Tylko kod autoryzacyjny, który backend sam wymienia w Google (ADR-005). Gotowego
    # access tokenu od klienta nie przyjmujemy, bo Google nie mówi, dla jakiej aplikacji
    # go wydał, więc token z innej aplikacji pozwoliłby zalogować się na cudze konto.
    access_token = None
    id_token = None
    code = serializers.CharField(
        help_text="Kod autoryzacyjny z adresu, na który Google przekierował po zalogowaniu."
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        user = attrs["user"]
        if not user.is_active:
            raise serializers.ValidationError("Konto jest zablokowane.")
        if not EmailAddress.objects.filter(user=user, email=user.email, verified=True).exists():
            raise serializers.ValidationError("Adres e-mail tego konta nie jest potwierdzony.")
        return attrs


class GoogleLoginView(SocialLoginView):
    """Logowanie i rejestracja kontem Google, z tymi samymi ciasteczkami JWT co logowanie e-mailem.

    GET daje adres strony logowania Google. Google wraca na `FRONTEND_URL/logowanie/google`
    z kodem w adresie, a frontend wysyła ten kod tutaj metodą POST.
    """

    serializer_class = GoogleLoginSerializer
    adapter_class = GoogleAdapter
    client_class = OAuth2Client

    @property
    def callback_url(self):
        return self.adapter_class(self.request).get_callback_url(self.request, app=None)

    @extend_schema(
        summary="Adres strony logowania Google",
        description=(
            "Frontend zapamiętuje `state`, przekierowuje przeglądarkę na `authorization_url` "
            "i po powrocie sprawdza, czy `state` w adresie się zgadza (ochrona przed CSRF)."
        ),
        responses=inline_serializer(
            "GoogleAuthorization",
            {"authorization_url": serializers.URLField(), "state": serializers.CharField()},
        ),
    )
    def get(self, request):
        provider = self.adapter_class(request).get_provider()
        state = secrets.token_urlsafe(24)
        params = {
            "client_id": provider.app.client_id,
            "redirect_uri": self.callback_url,
            "response_type": "code",
            "scope": " ".join(provider.get_scope()),
            "state": state,
            "prompt": "select_account",
        }
        url = f"{self.adapter_class.authorize_url}?{urlencode(params)}"
        return Response({"authorization_url": url, "state": state})

    def login(self):
        super().login()
        # allauth przy logowaniu przez Google zakłada też sesję Django. API działa na JWT,
        # a sesja przetrwałaby wylogowanie, więc ją kończymy.
        logout(self.request._request)


@extend_schema_view(
    get=extend_schema(summary="Moje konto i profil wolontariusza"),
    put=extend_schema(summary="Zmiana konta i profilu"),
    patch=extend_schema(summary="Zmiana wybranych pól konta i profilu"),
)
@extend_schema(responses=UserSerializer)
class UserView(UserDetailsView):
    """Umiejętności i rodzaje wolontariatu wysyłamy jako listy id, a wracają z nazwami.
    Punkt na mapie można zapisać tylko ze zgodą na użycie lokalizacji."""

    serializer_class = UserUpdateSerializer

    def get_object(self):
        if self.request.method in SAFE_METHODS:
            return self.request.user
        # Z blokadą wiersza, żeby równoczesna zmiana nie przywróciła punktu po wycofaniu zgody
        # ani danych konta, które właśnie zostało usunięte.
        accounts = get_user_model().objects.select_for_update().filter(deleted_at=None)
        return get_object_or_404(accounts, pk=self.request.user.pk)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)


class PasswordChangeView(BasePasswordChangeView):
    # Według konta: zgadywać można tu tylko własne hasło, z dowolnego adresu.
    throttle_classes = [ScopedRateThrottle]

    @extend_schema(
        summary="Zmiana hasła; wylogowuje pozostałe sesje",
        responses=RestAuthDetailSerializer,
    )
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        # Stare tokeny już nie działają, więc bieżąca sesja dostaje nowe. Sesja z panelu admina
        # (bez tokenu) trwa dalej sama.
        if request.auth:
            set_jwt_cookies(response, *jwt_encode(request.user))
        return response


@extend_schema(summary="Eksport wszystkich moich danych do pliku JSON")
class UserExportView(generics.RetrieveAPIView):
    """Konto, profil, zgody, połączone konta Google, zgłoszenia i organizacje."""

    serializer_class = UserExportSerializer
    renderer_classes = [JSONRenderer]

    def get_object(self):
        return self.request.user

    def get_renderer_context(self):
        # Plik czyta człowiek, więc z wcięciami.
        return super().get_renderer_context() | {"indent": 2}

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        response["Content-Disposition"] = 'attachment; filename="wdzpd-moje-dane.json"'
        return response


class UserDeleteView(generics.GenericAPIView):
    """Konto znika od razu i nie da się go przywrócić. Zgłoszenia na nierozpoczęte akcje są
    wycofywane, a z historii, czyli z pozostałych zgłoszeń, znikają dane osobowe."""

    serializer_class = UserDeleteSerializer
    # Według konta, razem ze zmianą hasła: tu też zgadywać można tylko własne.
    throttle_scope = "dj_rest_auth"
    throttle_classes = [ScopedRateThrottle]

    @extend_schema(
        summary="Usunięcie mojego konta, potwierdzone hasłem albo przez Google",
        responses={
            204: None,
            409: OpenApiResponse(
                description="Konto administratora albo jedynego organizatora nadchodzących akcji."
            ),
        },
    )
    def post(self, request):
        self.get_serializer(data=request.data).is_valid(raise_exception=True)
        services.delete_account(request.user)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        unset_jwt_cookies(response)
        return response
