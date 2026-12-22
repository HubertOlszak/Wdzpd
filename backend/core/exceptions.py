from rest_framework import status
from rest_framework.exceptions import APIException


class Conflict(APIException):
    """Operacja nie pasuje do obecnego stanu, np. ponowne zatwierdzenie organizacji."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Operacja nie pasuje do obecnego stanu."
    default_code = "conflict"
