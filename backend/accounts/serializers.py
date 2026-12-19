"""Serializery kont dla endpointów dj-rest-auth (ADR-005, sekcja 6)."""

from allauth.account.utils import user_pk_to_url_str
from dj_rest_auth.registration.serializers import RegisterSerializer as BaseRegisterSerializer
from dj_rest_auth.serializers import PasswordResetSerializer as BasePasswordResetSerializer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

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


class UserSerializer(serializers.ModelSerializer):
    """Dane zalogowanego użytkownika. Profil wolontariusza dochodzi w osobnym zadaniu."""

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name"]
        read_only_fields = ["email"]
