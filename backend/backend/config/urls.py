from django.http import JsonResponse
from django.urls import include, path

urlpatterns = [
    path("api/v1/health/", lambda request: JsonResponse({"status": "ok"})),
    path("api/v1/auth/", include("apps.accounts.urls")),
]
