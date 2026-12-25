from django.urls import path
from . import views as v
urlpatterns = [
    path('reviews/', v.PublicReviews.as_view()),
    path('my/reviews/', v.MyReviews.as_view()),
    path('bookings/<int:pk>/review/', v.BookingReview.as_view()),
    path('staff/reviews/', v.StaffReviews.as_view()),
    path('staff/reviews/<int:pk>/moderate/', v.ModerateReview.as_view()),
    path('staff/reports/technicians/', v.TechnicianReport.as_view()),
    path('complaints/', v.MyComplaints.as_view()),
    path('complaints/<int:pk>/', v.MyComplaint.as_view()),
    path('complaints/<int:pk>/reply/', v.MyComplaintReply.as_view()),
    path('complaints/attachments/<int:pk>/', v.Attachment.as_view()),
    path('staff/complaints/', v.StaffComplaints.as_view()),
    path('staff/complaints/<int:pk>/', v.StaffComplaint.as_view()),
    path('staff/complaints/<int:pk>/reply/', v.StaffComplaintReply.as_view()),
    path('staff/complaints/<int:pk>/status/', v.ComplaintStatus.as_view()),
    path('staff/complaints/<int:pk>/archive/', v.ComplaintArchive.as_view()),
]
