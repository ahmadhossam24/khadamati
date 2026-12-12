from django.conf import settings

class DeliveryUnavailable(Exception):
    pass

def send_otp(phone, code):
    if settings.DEBUG and settings.OTP_PROVIDER == "console":
        print(f"[FIXPRO DEVELOPMENT OTP] {phone[-4:]}: {code}", flush=True)
        return
    raise DeliveryUnavailable("OTP delivery is not configured.")
