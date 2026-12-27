from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from apps.catalog.views import StandardPagination
from .models import Notification
from .services import target_links
from apps.realtime.events import notifications_changed

class NotificationSerializer(serializers.ModelSerializer):
    target_url = serializers.SerializerMethodField()
    def get_target_url(self,obj):
        return self.context.get('links',{}).get(obj.pk)
    class Meta:
        model=Notification
        fields=['id','kind','title','message','occurred_at','created_at','read_at','target_url']
        read_only_fields=fields

class ActiveUser(IsAuthenticated):
    def has_permission(self,request,view):
        return super().has_permission(request,view) and request.user.is_active

def inbox(request):
    return Notification.objects.filter(recipient=request.user)

@method_decorator(never_cache,name='dispatch')
class NotificationList(generics.GenericAPIView):
    permission_classes=[ActiveUser]
    pagination_class=StandardPagination
    def get(self,request):
        qs=inbox(request)
        unread=qs.filter(read_at__isnull=True)
        only=request.query_params.get('unread')
        if only not in (None,'true','false'):
            raise serializers.ValidationError({'unread':'Use true or false.'})
        page=list(self.paginate_queryset(unread if only=='true' else qs))
        data=NotificationSerializer(page,many=True,context={'links':target_links(request.user,page)}).data
        response=self.get_paginated_response(data)
        response.data['unread_count']=unread.count()
        return response

@method_decorator(never_cache,name='dispatch')
class UnreadCount(APIView):
    permission_classes=[ActiveUser]
    def get(self,request):
        return Response({'unread_count':inbox(request).filter(read_at__isnull=True).count()})

@method_decorator(never_cache,name='dispatch')
class MarkRead(APIView):
    permission_classes=[ActiveUser]
    def post(self,request,pk):
        if request.data: raise serializers.ValidationError({'detail':'No fields expected.'})
        row=get_object_or_404(inbox(request),pk=pk)
        if inbox(request).filter(pk=pk,read_at__isnull=True).update(read_at=timezone.now()):
            notifications_changed([request.user.pk])
        row.refresh_from_db()
        return Response(NotificationSerializer(row,context={'links':target_links(request.user,[row])}).data)

@method_decorator(never_cache,name='dispatch')
class MarkAllRead(APIView):
    permission_classes=[ActiveUser]
    def post(self,request):
        if request.data: raise serializers.ValidationError({'detail':'No fields expected.'})
        updated=inbox(request).filter(read_at__isnull=True).update(read_at=timezone.now())
        if updated: notifications_changed([request.user.pk])
        return Response({'marked_count':updated,'unread_count':inbox(request).filter(read_at__isnull=True).count()})
