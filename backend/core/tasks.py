from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection


# Błędy smtplib i sieci to podklasy OSError. Kolejne próby po 30 s, 1, 2, 4 i 8 minutach, potem
# co 10 minut, razem przez około 45 minut. Ostatni błąd zostaje w logach workera.
@shared_task(
    autoretry_for=(OSError,),
    max_retries=8,
    retry_backoff=30,
    retry_backoff_max=600,
    retry_jitter=False,
)
def send_email(message):
    """Wysyła e-mail przygotowany przez `core.mail.QueuedEmailBackend`."""
    message = dict(message)
    content_subtype = message.pop("content_subtype")
    email = EmailMultiAlternatives(
        **message, connection=get_connection(settings.EMAIL_TRANSPORT_BACKEND)
    )
    email.content_subtype = content_subtype
    email.send()
