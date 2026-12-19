from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings


class AccountAdapter(DefaultAccountAdapter):
    """Dopasowanie allauth do API: linki do frontendu, bez komunikatów Django."""

    def get_email_confirmation_url(self, request, emailconfirmation):
        # Frontend wysyła klucz z linku do /api/v1/auth/registration/verify-email/.
        return f"{settings.FRONTEND_URL}/aktywacja/{emailconfirmation.key}"

    def add_message(self, *args, **kwargs):
        # API zwraca komunikaty w odpowiedzi; komunikaty Django trafiałyby tylko do ciasteczka.
        pass
