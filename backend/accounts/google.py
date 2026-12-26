from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from django.conf import settings


class GoogleAdapter(GoogleOAuth2Adapter):
    def get_callback_url(self, request, app):
        # Ten sam adres musi być w przekierowaniu do Google i przy wymianie kodu.
        return f"{settings.FRONTEND_URL}/logowanie/google"

    def get_account_uid(self, code):
        """Id konta Google, do którego należy kod. Nikogo nie loguje ani nie zakłada konta."""
        app = self.get_provider().app
        response = self.get_client(self.request, app).get_access_token(code)
        token = self.parse_token(response)
        return self.complete_login(self.request, app, token, response=response).account.uid
