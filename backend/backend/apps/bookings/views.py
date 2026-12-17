from django.db.models import Q, Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from apps.accounts.permissions import PortalPermission
from apps.catalog.views import StandardPagination
from .models import Booking, BookingAttachment, TechnicianAssignment, CompletionTechnician
from .assignment_services import is_technician
from .serializers import (BookingSerializer, StaffBookingSerializer, CreateBookingSerializer, HistorySerializer, StaffHistorySerializer, TransitionSerializer, CancelSerializer, ScheduleSerializer)
from .services import create_booking, transition_booking, schedule_booking, WorkflowError
from .workflow import STATUSES, CANCELED


def manager(user):
    return user.is_authenticated and user.is_active and user.has_perm('accounts.access_manager_portal')

def customer(user):
    return user.is_authenticated and user.is_active and user.has_perm('accounts.access_customer_portal')

def base_query():
    return Booking.objects.select_related('service').prefetch_related(
        'attachments',
        Prefetch('assignments', queryset=TechnicianAssignment.objects.filter(unassigned_at__isnull=True).select_related('technician'), to_attr='current_assignments'),
        Prefetch('completion_technicians', queryset=CompletionTechnician.objects.select_related('technician')),
    )

def filter_bookings(request, qs, staff=False):
    status = request.query_params.get('status')
    if status:
        if status not in dict(STATUSES): raise serializers.ValidationError({'status':'Unknown booking status.'})
        qs = qs.filter(status=status)
    if staff:
        term = request.query_params.get('search','').strip()[:160]
        if term:
            qs = qs.filter(Q(reference__icontains=term) | Q(customer_name__icontains=term) | Q(contact_phone__icontains=term) | Q(service__name__icontains=term))
        guest = request.query_params.get('guest')
        if guest in ('true','false'): qs = qs.filter(customer__isnull=guest=='true')
    return qs

class BookingSubmitThrottle(SimpleRateThrottle):
    scope = 'booking_submit'
    rate = '60/hour'
    def get_cache_key(self, request, view):
        if request.method != 'POST': return None
        # Do not trust arbitrary forwarded headers. In Docker this may be shared by proxy users.
        ident = f'user:{request.user.pk}' if request.user.is_authenticated else f'peer:{request.META.get("REMOTE_ADDR", "unknown")}'
        return self.cache_format % {'scope': self.scope, 'ident': ident}

@method_decorator(csrf_protect, name='dispatch')
@method_decorator(never_cache, name='dispatch')
class Bookings(generics.GenericAPIView):
    permission_classes = [AllowAny]
    throttle_classes = [BookingSubmitThrottle]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    pagination_class = StandardPagination
    def get(self, request):
        if not customer(request.user) or request.user.is_staff: return Response({'detail':'Customer access required.'},status=403)
        qs = filter_bookings(request, base_query().filter(customer=request.user))
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(BookingSerializer(page,many=True).data)
    def post(self, request):
        user = request.user
        if user.is_authenticated and (not customer(user) or user.is_staff):
            return Response({'detail':'Use a customer account or sign out to book.'},status=403)
        # Reject attempts to set internal fields, including customer_id or status.
        allowed = set(CreateBookingSerializer().fields)
        if set(request.data) - allowed: return Response({'detail':'Unexpected booking fields.'},status=400)
        data = request.data
        if hasattr(data,'getlist'):
            if 'images' in data and len(data.getlist('images')) != len(request.FILES.getlist('images')):
                return Response({'detail':'Images must be uploaded as files.'},status=400)
            data = {k:data.get(k) for k in data if k!='images'} | {'images':request.FILES.getlist('images')}
        serializer = CreateBookingSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        try: booking = create_booking(customer=user if user.is_authenticated else None, **serializer.validated_data)
        except WorkflowError as exc: return Response({'detail':str(exc)},status=400)
        if not user.is_authenticated:
            return Response({'reference':booking.reference,'status':booking.status,'status_label':booking.get_status_display()},status=201)
        return Response(BookingSerializer(booking).data,status=201)

@method_decorator(never_cache, name='dispatch')
class CustomerBooking(APIView):
    permission_classes = [PortalPermission]
    role = 'Customer'
    def get_booking(self, request, pk):
        if request.user.is_staff: raise Http404
        return get_object_or_404(base_query(), pk=pk, customer=request.user)
    def get(self, request, pk): return Response(BookingSerializer(self.get_booking(request,pk)).data)

class CustomerHistory(CustomerBooking):
    def get(self, request, pk): return Response(HistorySerializer(self.get_booking(request,pk).history.all(),many=True).data)

class CustomerCancel(CustomerBooking):
    http_method_names = ['post','options']
    def post(self, request, pk):
        self.get_booking(request,pk)
        serializer = CancelSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        try: booking = transition_booking(pk,request.user,CANCELED,serializer.validated_data['reason'])
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(BookingSerializer(booking).data)

@method_decorator(never_cache, name='dispatch')
class StaffBookings(generics.ListAPIView):
    role='Manager'
    permission_classes=[PortalPermission]
    serializer_class=StaffBookingSerializer
    pagination_class=StandardPagination
    def get_queryset(self): return filter_bookings(self.request,base_query(),staff=True)

@method_decorator(never_cache, name='dispatch')
class StaffBooking(APIView):
    role='Manager'
    permission_classes=[PortalPermission]
    def get(self,request,pk): return Response(StaffBookingSerializer(get_object_or_404(base_query(),pk=pk)).data)

class StaffHistory(StaffBooking):
    def get(self,request,pk): return Response(StaffHistorySerializer(get_object_or_404(Booking,pk=pk).history.all(),many=True).data)

class StaffTransition(StaffBooking):
    http_method_names=['post','options']
    def post(self,request,pk):
        serializer=TransitionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        data=serializer.validated_data
        try: booking=transition_booking(pk,request.user,data['status'],data['reason'],manager=True)
        except Booking.DoesNotExist: raise Http404
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(StaffBookingSerializer(booking).data)

class StaffSchedule(StaffBooking):
    http_method_names=['post','options']
    def post(self,request,pk):
        serializer=ScheduleSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        try: booking=schedule_booking(pk,serializer.validated_data['scheduled_at'])
        except Booking.DoesNotExist: raise Http404
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(StaffBookingSerializer(booking).data)

@method_decorator(never_cache,name='dispatch')
class Attachment(APIView):
    def get(self,request,pk):
        qs=BookingAttachment.objects.select_related('booking')
        if not manager(request.user):
            if is_technician(request.user):
                qs=qs.filter(booking__assignments__technician=request.user, booking__assignments__unassigned_at__isnull=True)
            elif customer(request.user) and not request.user.is_staff:
                qs=qs.filter(booking__customer=request.user)
            else: raise Http404
        obj=get_object_or_404(qs,pk=pk)
        try: file=obj.image.open('rb')
        except FileNotFoundError: raise Http404
        response=FileResponse(file,content_type='image/jpeg',as_attachment=True,filename=f'booking-photo-{pk}.jpg')
        response['Cache-Control']='private, no-store'
        response['X-Content-Type-Options']='nosniff'
        return response
