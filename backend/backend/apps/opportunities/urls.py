from django.urls import path
from . import views as v
urlpatterns=[
    path('advertisement-requests/',v.SubmitAdRequest.as_view()),
    path('applications/',v.SubmitApplication.as_view()),
    path('advertisements/',v.PublicAds.as_view()),
    path('advertisements/<int:pk>/',v.PublicAd.as_view()),
    path('advertisements/<int:pk>/image/',v.PublicAdImage.as_view()),
    path('staff/advertisement-requests/',v.StaffAdRequests.as_view()),
    path('staff/advertisement-requests/<int:pk>/',v.StaffAdRequest.as_view()),
    path('staff/advertisement-requests/<int:pk>/decision/',v.RequestDecision.as_view()),
    path('staff/advertisement-requests/<int:pk>/image/',v.StaffRequestImage.as_view()),
    path('staff/applications/',v.StaffApplications.as_view()),
    path('staff/applications/<int:pk>/',v.StaffApplication.as_view()),
    path('staff/applications/<int:pk>/decision/',v.TechDecision.as_view()),
    path('staff/applications/<int:pk>/cv/',v.StaffCV.as_view()),
    path('staff/advertisements/',v.StaffAds.as_view()),
    path('staff/advertisements/<int:pk>/',v.StaffAd.as_view()),
    path('staff/advertisements/<int:pk>/status/',v.StaffAdStatus.as_view()),
    path('staff/advertisements/<int:pk>/image/',v.StaffAdImage.as_view()),
]
