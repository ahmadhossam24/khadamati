from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient
from apps.accounts.models import User, OTPChallenge
from apps.accounts.roles import assign_role

@override_settings(DEBUG=True, OTP_PROVIDER="console")
class AuthTests(TestCase):
    phone = "+12025550123"
    root = "/api/v1/auth/"
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.csrf = self.client.get(self.root+"csrf/").json()["csrf_token"]
    def post(self, endpoint, data):
        return self.client.post(self.root+endpoint, data, format="json", HTTP_X_CSRFTOKEN=self.csrf)
    def issue(self, phone=None):
        with patch("apps.accounts.services.generate_code", return_value="012345"), patch("apps.accounts.services.send_otp"):
            r = self.post("request-otp/", {"phone_number":phone or self.phone})
        self.assertEqual(r.status_code,202,r.content)
        return r.json()["challenge_id"]
    def verify(self, cid, code="012345", phone=None):
        return self.post("verify-otp/", {"phone_number":phone or self.phone,"challenge_id":cid,"code":code})
    def test_csrf_required_even_anonymous(self):
        self.assertEqual(self.client.post(self.root+"request-otp/", {"phone_number":self.phone}, format="json").status_code,403)
        self.assertEqual(self.client.post(self.root+"verify-otp/", {}, format="json").status_code,403)
    def test_register_login_logout_replay(self):
        cid=self.issue()
        self.assertFalse(User.objects.exists())
        self.assertNotEqual(OTPChallenge.objects.get(pk=cid).code_digest,"012345")
        r=self.verify(cid)
        self.assertEqual(r.status_code,200,r.content)
        self.csrf=r.json()["csrf_token"]
        u=User.objects.get(phone_number=self.phone)
        self.assertFalse(u.has_usable_password())
        self.assertIsNotNone(u.phone_verified_at)
        self.assertEqual(r.json()["user"]["roles"],["Customer"])
        self.assertEqual(self.client.get(self.root+"me/").status_code,200)
        self.assertEqual(self.post("logout/",{}).status_code,200)
        self.csrf=self.client.get(self.root+"csrf/").json()["csrf_token"]
        self.assertEqual(self.verify(cid).status_code,400)
        self.assertEqual(self.client.get(self.root+"me/").status_code,403)
    def test_attempts_persist_and_lock(self):
        cid=self.issue()
        for _ in range(5): self.assertEqual(self.verify(cid,"999999").status_code,400)
        self.assertEqual(OTPChallenge.objects.get(pk=cid).attempt_count,5)
        self.assertEqual(self.verify(cid).status_code,400)
        self.assertFalse(User.objects.exists())
    def test_expired(self):
        cid=self.issue()
        OTPChallenge.objects.filter(pk=cid).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.verify(cid).status_code,400)
    def test_resend_invalidates_old_and_cooldown(self):
        cid=self.issue()
        self.assertEqual(self.post("request-otp/",{"phone_number":self.phone}).status_code,429)
        OTPChallenge.objects.filter(pk=cid).update(created_at=timezone.now()-timedelta(seconds=61))
        new=self.issue()
        self.assertEqual(self.verify(cid).status_code,400)
        self.assertEqual(self.verify(new).status_code,200)
    def test_phone_hour_limit(self):
        for _ in range(5):
            cid=self.issue()
            OTPChallenge.objects.filter(pk=cid).update(created_at=timezone.now()-timedelta(seconds=61))
        self.assertEqual(self.post("request-otp/",{"phone_number":self.phone}).status_code,429)
    def test_staff_role_is_preserved(self):
        u=User.objects.create_user(self.phone)
        assign_role(u,"Technician")
        r=self.verify(self.issue())
        self.assertEqual(r.json()["user"]["roles"],["Technician"])
        self.assertEqual(self.client.get(self.root+"access/technician/").status_code,200)
        self.assertEqual(self.client.get(self.root+"access/manager/").status_code,403)
        self.assertEqual(self.client.get(self.root+"access/support/").status_code,403)
    def test_disabled_account(self):
        User.objects.create_user(self.phone,is_active=False)
        self.assertEqual(self.verify(self.issue()).status_code,400)
    def test_profile_cannot_elevate(self):
        r=self.verify(self.issue()); self.csrf=r.json()["csrf_token"]
        r=self.client.patch(self.root+"me/",{"is_superuser":True},format="json",HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.status_code,400)
        self.assertFalse(User.objects.get().is_superuser)
    def test_unique_normalized_phone(self):
        User.objects.create_user(self.phone)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("+1 202 555 0123")
    def test_challenge_cannot_be_used_for_other_phone(self):
        self.assertEqual(self.verify(self.issue(),phone="+12025550124").status_code,400)
    @override_settings(OTP_PROVIDER="disabled")
    def test_no_provider(self):
        self.assertEqual(self.post("request-otp/",{"phone_number":self.phone}).status_code,503)
    def test_provider_failure(self):
        from apps.accounts.providers import DeliveryUnavailable
        with patch("apps.accounts.services.send_otp",side_effect=DeliveryUnavailable):
            self.assertEqual(self.post("request-otp/",{"phone_number":self.phone}).status_code,503)
        self.assertIsNotNone(OTPChallenge.objects.get().invalidated_at)
    def test_role_permissions(self):
        for role in ("Customer","Technician","Support","Manager"):
            u=User.objects.create_user(self.phone) if not User.objects.exists() else User.objects.get()
            assign_role(u,role)
            self.client.force_login(u)
            for portal in ("Customer","Technician","Support","Manager"):
                self.assertEqual(self.client.get(self.root+f"access/{portal.lower()}/").status_code,200 if role==portal else 403)
