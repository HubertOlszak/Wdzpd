"""Serializery kont dla endpointów dj-rest-auth (ADR-005, sekcja 6)."""

from allauth.account.utils import user_pk_to_url_str
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.client import OAuth2Error
from dj_rest_auth.registration.serializers import RegisterSerializer as BaseRegisterSerializer
from dj_rest_auth.serializers import PasswordChangeSerializer as BasePasswordChangeSerializer
from dj_rest_auth.serializers import (
    PasswordResetConfirmSerializer as BasePasswordResetConfirmSerializer,
)
from dj_rest_auth.serializers import PasswordResetSerializer as BasePasswordResetSerializer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm as BaseSetPasswordForm
from django.utils import timezone
from rest_framework import serializers

from core.serializers import PointSerializer
from dictionaries.serializers import CategorySerializer, SkillSerializer

from . import services
from .google import GoogleAdapter

User = get_user_model()


class RegisterSerializer(BaseRegisterSerializer):
    """Rejestracja adresem e-mail i hasłem. Konto działa dopiero po kliknięciu linku z e-maila."""

    # dj-rest-auth wymaga pola username, gdy nie ma go w ACCOUNT_SIGNUP_FIELDS (błąd biblioteki).
    username = None
    terms_accepted = serializers.BooleanField(
        write_only=True,
        help_text="Akceptacja regulaminu i polityki prywatności (założenia 3.4). Musi być true.",
    )

    def validate_email(self, email):
        email = super().validate_email(email).strip().lower()
        # Biblioteka sprawdza tylko adresy potwierdzone, a drugie konto na adres jeszcze
        # niepotwierdzony kończyłoby się błędem unikalności w bazie.
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError("Konto z tym adresem e-mail już istnieje.")
        return email

    def validate_terms_accepted(self, accepted):
        if not accepted:
            raise serializers.ValidationError("Bez akceptacji regulaminu nie można założyć konta.")
        return accepted

    def custom_signup(self, request, user):
        user.terms_accepted_at = timezone.now()
        user.save(update_fields=["terms_accepted_at"])


def frontend_password_reset_url(request, user, token):
    return f"{settings.FRONTEND_URL}/nowe-haslo/{user_pk_to_url_str(user)}/{token}"


class PasswordResetSerializer(BasePasswordResetSerializer):
    """Link z e-maila prowadzi do frontendu, który wysyła uid, token i nowe hasło do API."""

    def get_email_options(self):
        return {"url_generator": frontend_password_reset_url}


class SetPasswordForm(BaseSetPasswordForm):
    def save(self, commit=True):
        services.set_password(self.user, self.cleaned_data["new_password1"])
        return self.user


class PasswordResetConfirmSerializer(BasePasswordResetConfirmSerializer):
    set_password_form_class = SetPasswordForm


class PasswordChangeSerializer(BasePasswordChangeSerializer):
    set_password_form_class = SetPasswordForm


class UserSerializer(serializers.ModelSerializer):
    """Konto i profil wolontariusza w odpowiedziach, także po zalogowaniu."""

    # Tylko do odczytu, bo tego serializera używa też oryginalny widok z dj-rest-auth.
    skills = SkillSerializer(many=True, read_only=True)
    categories = CategorySerializer(many=True, read_only=True)
    location = PointSerializer(
        allow_null=True, read_only=True, help_text="Środek obszaru zainteresowania."
    )
    has_password = serializers.BooleanField(
        source="has_usable_password",
        read_only=True,
        help_text="`false`: konto tylko z Google, więc nie ma hasła do zmiany ani potwierdzania.",
    )

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "city",
            "location",
            "search_radius_km",
            "skills",
            "categories",
            "location_consent",
            "has_password",
            "is_staff",
        ]
        read_only_fields = fields
        extra_kwargs = {
            "is_staff": {"help_text": "Czy to administrator, np. żeby pokazać mu panel."}
        }


class UserUpdateSerializer(serializers.ModelSerializer):
    """Pola, które zmienia użytkownik; słowniki przez id. Odpowiedź ma postać UserSerializer."""

    location = PointSerializer(
        allow_null=True,
        required=False,
        help_text="Środek obszaru zainteresowania. Wymaga `location_consent`, a zmiana "
        "miejscowości bez nowego punktu usuwa stary.",
    )

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "city",
            "location",
            "search_radius_km",
            "skills",
            "categories",
            "location_consent",
        ]
        extra_kwargs = {
            "search_radius_km": {"min_value": 1},
            "location_consent": {"help_text": "Wycofanie zgody (`false`) usuwa zapisany punkt."},
        }

    def validate(self, attrs):
        if not attrs.get("location_consent", self.instance.location_consent):
            if attrs.get("location") is not None:
                raise serializers.ValidationError(
                    {"location": ["Punkt na mapie wymaga zgody na użycie lokalizacji."]}
                )
            attrs["location"] = None
        elif "location" not in attrs and self._moves_to_other_city(attrs):
            # Stary punkt wskazywałby poprzednią okolicę, tak jak w akcjach.
            attrs["location"] = None
        return attrs

    def _moves_to_other_city(self, attrs):
        # Dopisanie miejscowości do samego punktu ani jej usunięcie nie zmienia okolicy.
        old, new = self.instance.city, attrs.get("city")
        return bool(old and new) and old != new

    def to_representation(self, user):
        return UserSerializer(user, context=self.context).data


class UserDeleteSerializer(serializers.Serializer):
    """Potwierdzenie usunięcia konta: hasło albo świeże logowanie połączonym kontem Google."""

    password = serializers.CharField(max_length=128, required=False, help_text="Obecne hasło.")
    code = serializers.CharField(
        required=False,
        help_text="Kod z ponownego logowania przez Google, zdobyty tak samo jak do logowania.",
    )

    def validate(self, attrs):
        if attrs.keys() not in ({"password"}, {"code"}):
            raise serializers.ValidationError("Podaj hasło albo kod z logowania przez Google.")
        return attrs

    def validate_password(self, password):
        if not self.context["request"].user.check_password(password):
            raise serializers.ValidationError("Nieprawidłowe hasło.")
        return password

    def validate_code(self, code):
        request = self.context["request"]
        try:
            uid = GoogleAdapter(request._request).get_account_uid(code)
        except OAuth2Error as error:
            raise serializers.ValidationError("Google nie przyjął kodu.") from error
        linked = SocialAccount.objects.filter(user=request.user, provider="google", uid=uid)
        if not linked.exists():
            raise serializers.ValidationError("To inne konto Google niż połączone z Twoim kontem.")
        return code
