import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

pytestmark = pytest.mark.django_db

User = get_user_model()


def test_login_is_email_without_username():
    user = User.objects.create_user(" Ola@Example.COM ", password="długie-hasło-testowe")

    assert user.email == "ola@example.com"
    assert user.get_username() == "ola@example.com"
    assert "username" not in [field.name for field in User._meta.get_fields()]


def test_email_is_unique_regardless_of_case():
    User.objects.create_user("ola@example.com")

    with pytest.raises(IntegrityError):
        User.objects.create_user("OLA@example.com")


def test_superuser_is_administrator():
    admin = User.objects.create_superuser("admin@example.com", password="długie-hasło-testowe")

    assert admin.is_staff and admin.is_superuser


def test_email_is_required():
    with pytest.raises(ValueError):
        User.objects.create_user("")
