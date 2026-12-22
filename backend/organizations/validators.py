from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

NIP_WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)
LOGO_MAX_MB = 2

validate_krs = RegexValidator(r"^[0-9]{10}\Z", "KRS to 10 cyfr, razem z zerami na początku.")


def validate_nip(value):
    if len(value) != 10 or not (value.isascii() and value.isdigit()):
        raise ValidationError("NIP to 10 cyfr, bez kresek i spacji.")
    # Ostatnia cyfra to suma kontrolna; reszta 10 nie występuje w poprawnych numerach.
    checksum = sum(w * int(d) for w, d in zip(NIP_WEIGHTS, value, strict=False)) % 11
    if checksum != int(value[9]):
        raise ValidationError("Nieprawidłowy NIP: nie zgadza się cyfra kontrolna.")


def validate_logo_size(file):
    if file.size > LOGO_MAX_MB * 1024 * 1024:
        raise ValidationError(f"Logo może mieć najwyżej {LOGO_MAX_MB} MB.")
