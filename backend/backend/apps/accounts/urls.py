from django.urls import path
from .views import CSRFView, RequestOTPView, VerifyOTPView, MeView, LogoutView, PortalView
urlpatterns = [
    path("csrf/", CSRFView.as_view()),
    path("request-otp/", RequestOTPView.as_view()),
    path("verify-otp/", VerifyOTPView.as_view()),
    path("me/", MeView.as_view()),
    path("logout/", LogoutView.as_view()),
] + [path(f"access/{role.lower()}/", PortalView.as_view(role=role)) for role in ("Customer","Technician","Support","Manager")]
