"""Kolejka zadań, wysyłka e-maili przez workera i harmonogram zadań okresowych (issue #14)."""

import smtplib

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail import EmailMessage, EmailMultiAlternatives, send_mail
from django.db import transaction
from kombu.exceptions import OperationalError

from config import celery_app
from config import settings as project_settings
from core.tasks import send_email

LOCMEM = "django.core.mail.backends.locmem.EmailBackend"


@pytest.fixture(autouse=True)
def _queued_email(settings):
    # Testy Django podmieniają EMAIL_BACKEND na locmem. Tutaj sprawdzamy ten prawdziwy, a locmem
    # zastępuje dopiero SMTP.
    settings.EMAIL_BACKEND = project_settings.EMAIL_BACKEND
    settings.EMAIL_TRANSPORT_BACKEND = LOCMEM


@pytest.fixture
def queue(monkeypatch):
    """Zamiast wykonywać zadania, zapisuje, co trafiłoby do kolejki."""
    queued = []
    monkeypatch.setattr(send_email, "delay", queued.append)
    return queued


@pytest.fixture
def broken_smtp(monkeypatch):
    """Serwer SMTP, który odrzuca zadaną liczbę prób, a potem działa."""

    class Smtp:
        failures = 0
        error = smtplib.SMTPServerDisconnected("Serwer zerwał połączenie")
        attempts = 0

    deliver = mail.backends.locmem.EmailBackend.send_messages

    def send_messages(self, messages):
        Smtp.attempts += 1
        if Smtp.attempts <= Smtp.failures:
            raise Smtp.error
        return deliver(self, messages)

    monkeypatch.setattr(mail.backends.locmem.EmailBackend, "send_messages", send_messages)
    return Smtp


@pytest.fixture
def api_register(client):
    def register(email):
        password = "długie-hasło-testowe"
        data = {
            "email": email,
            "password1": password,
            "password2": password,
            "terms_accepted": True,
        }
        return client.post("/api/v1/auth/registration/", data, content_type="application/json")

    return register


# E-maile


@pytest.mark.django_db(transaction=True)
def test_email_reaches_smtp_unchanged():
    message = EmailMultiAlternatives(
        "Zażółć gęślą jaźń",
        "Treść",
        "Wdzpd <nadawca@example.com>",
        ["ola@example.com"],
        cc=["kopia@example.com"],
        bcc=["ukryta@example.com"],
        reply_to=["odpowiedz@example.com"],
        headers={"X-Test": "1"},
    )
    message.attach_alternative("<p>Treść</p>", "text/html")

    assert message.send() == 1

    [sent] = mail.outbox
    for field in ["subject", "body", "from_email", "to", "cc", "bcc", "reply_to", "extra_headers"]:
        assert getattr(sent, field) == getattr(message, field), field
    assert [tuple(a) for a in sent.alternatives] == [("<p>Treść</p>", "text/html")]


@pytest.mark.django_db(transaction=True)
def test_html_only_email_keeps_its_type():
    message = EmailMessage("Temat", "<p>Treść</p>", to=["ola@example.com"])
    message.content_subtype = "html"

    message.send()

    assert mail.outbox[0].message().get_content_type() == "text/html"


@pytest.mark.django_db(transaction=True)
def test_request_only_queues_the_email(api_register, queue):
    response = api_register("ola@example.com")

    assert response.status_code == 201
    assert mail.outbox == []
    [message] = queue
    assert message["to"] == ["ola@example.com"]
    assert "/aktywacja/" in message["body"]


@pytest.mark.django_db(transaction=True)
def test_email_waits_for_commit_and_disappears_with_rollback(queue):
    with transaction.atomic():
        send_mail("Zapisane", "", None, ["ola@example.com"])
        assert queue == []
    with pytest.raises(RuntimeError), transaction.atomic():
        send_mail("Wycofane", "", None, ["ola@example.com"])
        raise RuntimeError

    assert [message["subject"] for message in queue] == ["Zapisane"]


def test_attachments_are_refused(queue):
    message = EmailMessage("Temat", "Treść", to=["ola@example.com"])
    message.attach("plik.pdf", b"%PDF", "application/pdf")

    with pytest.raises(ValueError, match="link"):
        message.send()
    assert queue == []


@pytest.mark.django_db(transaction=True)
def test_unavailable_queue_is_reported(monkeypatch):
    def fail(message):
        raise OperationalError

    monkeypatch.setattr(send_email, "delay", fail)

    with pytest.raises(OperationalError):
        send_mail("Temat", "", None, ["ola@example.com"])
    # Nadawca, któremu to obojętne, dostaje tylko wpis w logach.
    send_mail("Temat", "", None, ["ola@example.com"], fail_silently=True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "error", [smtplib.SMTPServerDisconnected("x"), ConnectionRefusedError(), TimeoutError()]
)
def test_email_is_retried_after_smtp_failure(broken_smtp, monkeypatch, error):
    # Poza testem ponowienie idzie do kolejki; tutaj wykonuje się od razu, bez wyjątku Retry.
    monkeypatch.setitem(celery_app.conf, "task_eager_propagates", False)
    broken_smtp.failures = 2
    broken_smtp.error = error

    send_mail("Temat", "", None, ["ola@example.com"])

    assert broken_smtp.attempts == 3
    assert len(mail.outbox) == 1


def test_retries_end_within_an_hour():
    delays = [
        min(send_email.retry_backoff * 2**retry, send_email.retry_backoff_max)
        for retry in range(send_email.max_retries)
    ]

    # Redis oddaje zadanie drugi raz, gdy czeka ono ponad godzinę (visibility_timeout).
    assert max(delays) < 3600
    assert 30 * 60 < sum(delays) < 3600


# Harmonogram i wzór dla zadań


def test_scheduled_tasks_exist(settings):
    celery_app.loader.import_default_modules()

    for name, entry in settings.CELERY_BEAT_SCHEDULE.items():
        assert entry["task"] in celery_app.tasks, name


def test_tasks_take_only_plain_data():
    # W kolejce jest JSON, więc zadanie dostaje id, a nie obiekt z bazy.
    with pytest.raises(Exception, match="serializ"):
        send_email.delay(get_user_model()())
