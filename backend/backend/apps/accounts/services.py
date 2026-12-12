import uuid
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import OTPChallenge, RateBucket, User
from .otp_crypto import bucket_digest, digest_code, generate_code, matches_code
from .providers import DeliveryUnavailable, send_otp
from .roles import assign_role

OTP_TTL = 300
RESEND_SECONDS = 60
MAX_ATTEMPTS = 5

class OTPError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def _consume_limits(rules, now):
    """Caller must hold an atomic transaction. Acquire locks in consistent order."""
    entries = sorted((bucket_digest(settings.OTP_PEPPER, kind, value), limit, seconds) for kind, value, limit, seconds in rules)
    buckets = []
    for key, limit, seconds in entries:
        RateBucket.objects.get_or_create(key=key, defaults={"window_started_at": now})
        row = RateBucket.objects.select_for_update().get(key=key)
        if now >= row.window_started_at + timedelta(seconds=seconds):
            row.window_started_at, row.count = now, 0
        buckets.append((row, limit))
    if any(row.count >= limit for row, limit in buckets):
        return False
    for row, _ in buckets:
        row.count += 1
        row.save(update_fields=["window_started_at", "count"])
    return True

def request_otp(phone, ip):
    if not (settings.DEBUG and settings.OTP_PROVIDER == "console"):
        raise OTPError("OTP delivery is not configured.", 503)
    now = timezone.now()
    code = generate_code()
    cid = uuid.uuid4()
    # Per-phone limits serialize concurrent requests; peer-IP limits deter bulk abuse.
    with transaction.atomic():
        allowed = _consume_limits([("send-phone", phone, 5, 3600), ("send-ip", ip, 60, 3600)], now)
        if not allowed:
            raise OTPError("Too many OTP requests. Try again later.", 429)
        if OTPChallenge.objects.filter(phone_number=phone, created_at__gt=now-timedelta(seconds=RESEND_SECONDS)).exists():
            raise OTPError("Wait before requesting another code.", 429)
        OTPChallenge.objects.filter(phone_number=phone, consumed_at__isnull=True, invalidated_at__isnull=True).update(invalidated_at=now)
        challenge = OTPChallenge.objects.create(id=cid, phone_number=phone, code_digest=digest_code(settings.OTP_PEPPER,cid,phone,code), expires_at=now+timedelta(seconds=OTP_TTL))
    # The external provider is called after the transaction commits.
    try:
        send_otp(phone, code)
    except (DeliveryUnavailable, OSError):
        OTPChallenge.objects.filter(pk=cid).update(invalidated_at=timezone.now())
        raise OTPError("OTP delivery unavailable. Try again later.", 503) from None
    OTPChallenge.objects.filter(pk=cid, invalidated_at__isnull=True).update(delivered_at=timezone.now())
    return challenge

def verify_otp(phone, cid, code, ip):
    if not (settings.DEBUG and settings.OTP_PROVIDER == "console"):
        raise OTPError("OTP delivery is not configured.", 503)
    now = timezone.now()
    user = None
    error = OTPError("Invalid or expired verification code.")
    with transaction.atomic():
        if not _consume_limits([("verify-phone",phone,20,3600),("verify-ip",ip,300,3600)],now):
            error = OTPError("Too many verification attempts. Try again later.", 429)
        else:
            challenge = OTPChallenge.objects.select_for_update().filter(pk=cid, phone_number=phone).first()
            if challenge and challenge.delivered_at and not challenge.consumed_at and not challenge.invalidated_at and challenge.expires_at > now and challenge.attempt_count < MAX_ATTEMPTS:
                challenge.attempt_count += 1
                if matches_code(settings.OTP_PEPPER, cid, phone, code, challenge.code_digest):
                    challenge.consumed_at = now
                    # Phone ownership is verified before a new customer is created.
                    user, created = User.objects.get_or_create(phone_number=phone, defaults={"phone_verified_at":now})
                    if created:
                        user.set_unusable_password()
                        user.save(update_fields=["password"])
                        assign_role(user, "Customer")
                    elif not user.is_active:
                        user = None
                    else:
                        User.objects.filter(pk=user.pk).update(phone_verified_at=now)
                        user.phone_verified_at = now
                challenge.save(update_fields=["attempt_count","consumed_at"])
    # Errors raised after commit so failed attempts and throttles persist.
    if user is None:
        raise error
    return user
