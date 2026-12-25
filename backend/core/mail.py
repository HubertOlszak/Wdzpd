from django.core.mail.backends.base import BaseEmailBackend
from django.db import transaction

from .tasks import send_email


class QueuedEmailBackend(BaseEmailBackend):
    """Oddaje e-maile do wysłania workerowi, więc żądanie nie czeka na serwer SMTP.

    Działa dla każdej wiadomości wysłanej przez Django (`send_mail`, allauth), także z zadania.
    """

    def send_messages(self, email_messages):
        for message in email_messages:
            self._queue(serialize(message))
        return len(email_messages)

    def _queue(self, message):
        # Po zatwierdzeniu transakcji, żeby nie wysłać wiadomości o czymś, co się wycofało.
        transaction.on_commit(lambda: send_email.delay(message), robust=self.fail_silently)


def serialize(message):
    """Zamienia wiadomość na dane, które da się zapisać w kolejce jako JSON."""
    if message.attachments:
        raise ValueError("E-maile nie mają załączników. Wyślij link do pliku.")
    return {
        "subject": str(message.subject),
        "body": str(message.body),
        "from_email": message.from_email,
        "to": message.to,
        "cc": message.cc,
        "bcc": message.bcc,
        "reply_to": message.reply_to,
        "headers": message.extra_headers,
        "content_subtype": message.content_subtype,
        "alternatives": [
            (str(content), mimetype)
            for content, mimetype in getattr(message, "alternatives", None) or []
        ],
    }
