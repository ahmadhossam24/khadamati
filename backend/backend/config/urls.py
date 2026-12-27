from django.http import JsonResponse
from django.urls import include, path
from apps.catalog import views as catalog
from apps.bookings import views as bookings
from apps.bookings import assignment_views as assignments

urlpatterns = [
    path("api/v1/support/", include("apps.support.urls")),
    path("api/v1/", include("apps.opportunities.urls")),
    path("api/v1/", include("apps.feedback.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path('api/v1/health/', lambda request: JsonResponse({'status':'ok'})),
    path('api/v1/auth/', include('apps.accounts.urls')),
    path('api/v1/services/', catalog.PublicServices.as_view()),
    path('api/v1/services/<slug:slug>/', catalog.PublicService.as_view()),
    path('api/v1/services/<slug:slug>/cover/', catalog.cover),
    path('api/v1/bookings/', bookings.Bookings.as_view()),
    path('api/v1/bookings/<int:pk>/', bookings.CustomerBooking.as_view()),
    path('api/v1/bookings/<int:pk>/history/', bookings.CustomerHistory.as_view()),
    path('api/v1/bookings/<int:pk>/cancel/', bookings.CustomerCancel.as_view()),
    path('api/v1/bookings/attachments/<int:pk>/', bookings.Attachment.as_view()),
    path('api/v1/staff/services/', catalog.StaffServices.as_view()),
    path('api/v1/staff/services/<int:pk>/', catalog.StaffService.as_view()),
    path('api/v1/staff/bookings/', bookings.StaffBookings.as_view()),
    path('api/v1/staff/bookings/<int:pk>/', bookings.StaffBooking.as_view()),
    path('api/v1/staff/bookings/<int:pk>/history/', bookings.StaffHistory.as_view()),
    path('api/v1/staff/bookings/<int:pk>/transition/', bookings.StaffTransition.as_view()),
    path('api/v1/staff/bookings/<int:pk>/schedule/', bookings.StaffSchedule.as_view()),
    path('api/v1/staff/technicians/', assignments.Technicians.as_view()),
    path('api/v1/staff/bookings/<int:pk>/assignments/', assignments.Assignments.as_view()),
    path('api/v1/staff/bookings/<int:pk>/assignments/<int:assignment_id>/unassign/', assignments.AssignmentAction.as_view()),
    path('api/v1/staff/bookings/<int:pk>/assignments/<int:assignment_id>/replace/', assignments.AssignmentAction.as_view(action='replace')),
    path('api/v1/technician/bookings/', assignments.TechnicianBookings.as_view()),
    path('api/v1/technician/bookings/<int:pk>/', assignments.TechnicianBooking.as_view()),
]
