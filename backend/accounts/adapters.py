from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden
from django.utils import timezone


class AccountAdapter(DefaultAccountAdapter):
    """Dopasowanie allauth do API: linki do frontendu, bez komunikatów Django."""

    def get_email_confirmation_url(self, request, emailconfirmation):
        # Frontend wysyła klucz z linku do /api/v1/auth/registration/verify-email/.
        return f"{settings.FRONTEND_URL}/aktywacja/{emailconfirmation.key}"

    def add_message(self, *args, **kwargs):
        # API zwraca komunikaty w odpowiedzi; komunikaty Django trafiałyby tylko do ciasteczka.
        pass

    def respond_user_inactive(self, request, user):
        # allauth przekierowałby na swoją stronę HTML, której API nie ma. Zablokowane konto
        # odrzuca widok logowania przez Google.
        return HttpResponseForbidden()


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        verified = {e.email.lower() for e in sociallogin.email_addresses if e.verified}
        # Bez adresu potwierdzonego przez Google nie zakładamy konta ani nie łączymy go
        # z istniejącym kontem o tym samym adresie.
        if not verified:
            raise PermissionDenied("Google nie potwierdził adresu e-mail tego konta.")
        user = sociallogin.user
        if sociallogin.is_existing and user.email.lower() in verified:
            address, _ = EmailAddress.objects.get_or_create(
                user=user, email=user.email, defaults={"primary": True}
            )
            if not address.verified:
                # Konto założone na ten adres, ale nigdy niepotwierdzone. Google dowodzi, że
                # adres należy do logującej się osoby, więc go potwierdzamy, a hasło kasujemy:
                # mógł je ustawić ktoś, kto założył konto na cudzy adres. allauth robi to samo,
                # ale dopiero po sprawdzeniu adresu, czyli za późno przy obowiązkowej aktywacji.
                user.set_unusable_password()
                user.save(update_fields=["password"])
                address.verified = True
                address.save(update_fields=["verified"])

    def save_user(self, request, sociallogin, form=None):
        # Nowe konto z Google: frontend pokazuje przy przycisku, że kontynuacja oznacza
        # akceptację regulaminu (założenia 3.4), tak jak pole terms_accepted przy rejestracji.
        sociallogin.user.terms_accepted_at = timezone.now()
        return super().save_user(request, sociallogin, form)
