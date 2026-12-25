from django.urls import path
from .views import NotificationList, UnreadCount, MarkRead, MarkAllRead
urlpatterns=[
    path('',NotificationList.as_view()),
    path('unread-count/',UnreadCount.as_view()),
    path('read-all/',MarkAllRead.as_view()),
    path('<int:pk>/read/',MarkRead.as_view()),
]
