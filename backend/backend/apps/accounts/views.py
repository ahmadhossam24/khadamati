from django.contrib.auth import login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from .serializers import OTPRequestSerializer, OTPVerifySerializer, ProfileSerializer
from .services import OTPError, request_otp, verify_otp
from .permissions import PortalPermission

# APIView is normally CSRF-exempt at the outer middleware boundary; explicitly
# protect anonymous OTP endpoints too, not merely authenticated session requests.
@method_decorator(csrf_protect, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class AuthView(APIView):
    pass

class CSRFView(AuthView):
    permission_classes = [AllowAny]
    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrf_token": get_token(request._request)})

class RequestOTPView(AuthView):
    permission_classes = [AllowAny]
    def post(self, request):
        if request.user.is_authenticated:
            return Response({"detail":"Sign out before starting another login."}, status=409)
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            challenge = request_otp(serializer.validated_data["phone_number"], request.META.get("REMOTE_ADDR", "unknown"))
        except OTPError as exc:
            return Response({"detail":str(exc)}, status=exc.status)
        return Response({"challenge_id":str(challenge.pk),"expires_in":300,"resend_after":60}, status=202)

class VerifyOTPView(AuthView):
    permission_classes = [AllowAny]
    def post(self, request):
        if request.user.is_authenticated:
            return Response({"detail":"Sign out before starting another login."}, status=409)
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user = verify_otp(data["phone_number"], data["challenge_id"], data["code"], request.META.get("REMOTE_ADDR", "unknown"))
        except OTPError as exc:
            return Response({"detail":str(exc)}, status=exc.status)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response({"user":ProfileSerializer(user).data,"csrf_token":get_token(request._request)})

class MeView(AuthView):
    def get(self, request):
        return Response(ProfileSerializer(request.user).data)
    def patch(self, request):
        serializer = ProfileSerializer(request.user, data=request.data, partial=True)
        if set(request.data) - {"first_name","last_name","email","default_address"}:
            return Response({"detail":"Only profile fields may be changed."}, status=400)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

class LogoutView(AuthView):
    def post(self, request):
        logout(request._request)
        return Response({"detail":"Signed out."})

class PortalView(AuthView):
    permission_classes = [PortalPermission]
    role = "Customer"
    def get(self, request):
        return Response({"role":self.role,"access":True})
