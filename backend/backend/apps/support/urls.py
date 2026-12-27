from django.urls import path
from . import views as v
urlpatterns=[
 path('conversations/',v.Conversations.as_view()),
 path('conversations/start/',v.Start.as_view()),
 path('conversations/<int:pk>/',v.Detail.as_view()),
 path('conversations/<int:pk>/bookings/',v.Bookings.as_view()),
 path('conversations/<int:pk>/bookings/<int:booking_id>/',v.LinkedBooking.as_view()),
 path('conversations/<int:pk>/messages/',v.Messages.as_view()),
 path('conversations/<int:pk>/read/',v.Read.as_view()),
 path('conversations/<int:pk>/status/',v.Status.as_view()),
 path('conversations/<int:pk>/assignment/',v.Assignment.as_view()),
 path('agents/',v.Agents.as_view()),
]
