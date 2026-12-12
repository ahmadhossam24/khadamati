import phonenumbers
from django.core.exceptions import ValidationError

def normalize_phone(value):
    try:
        if not isinstance(value, str) or not value.strip().startswith("+"):
            raise ValueError
        number = phonenumbers.parse(value.strip(), None)
        if number.extension or not phonenumbers.is_valid_number(number):
            raise ValueError
        return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    except (ValueError, phonenumbers.NumberParseException):
        raise ValidationError("Enter a valid international phone number, including +country code.")
