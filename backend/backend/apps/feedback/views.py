from django.db.models import Avg, Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from apps.accounts.models import User
from apps.accounts.permissions import PortalPermission
from apps.bookings.models import Booking
from apps.bookings.views import customer, manager
from apps.bookings.services import WorkflowError
from apps.bookings.assignment_serializers import technician_name
from apps.catalog.views import StandardPagination
from .models import Review, Complaint, ComplaintAttachment
from .serializers import (ReviewInput, ReviewSerializer, ModerationInput, PublicReviewSerializer,
                          ComplaintInput, ComplaintSerializer, StaffComplaintSerializer,
                          ComplaintDetailSerializer, ReplyInput, StatusInput)
from .workflow import REVIEW_STATES, PUBLISHED, COMPLAINT_STATES
from . import services

class CustomerPermission(BasePermission):
    def has_permission(self, request, view):
        return customer(request.user) and not request.user.is_staff

class CustomerBase:
    permission_classes = [CustomerPermission]

class ManagerBase:
    permission_classes = [PortalPermission]
    role = 'Manager'

def conflict(exc): return Response({'detail':str(exc)}, status=409)

@method_decorator(never_cache, name='dispatch')
class BookingReview(CustomerBase, APIView):
    def get(self, request, pk):
        booking = get_object_or_404(Booking, pk=pk, customer=request.user)
        row = Review.objects.filter(booking=booking).first()
        return Response(ReviewSerializer(row).data if row else None)
    def put(self, request, pk):
        data = ReviewInput(data=request.data); data.is_valid(raise_exception=True)
        try: row, created = services.save_review(pk, request.user, **data.validated_data)
        except WorkflowError as exc: return conflict(exc)
        return Response(ReviewSerializer(row).data, status=201 if created else 200)

@method_decorator(never_cache, name='dispatch')
class MyReviews(CustomerBase, generics.ListAPIView):
    serializer_class = ReviewSerializer
    pagination_class = StandardPagination
    def get_queryset(self):
        return Review.objects.filter(booking__customer=self.request.user).select_related('booking__service')

@method_decorator(never_cache, name='dispatch')
class StaffReviews(ManagerBase, generics.ListAPIView):
    serializer_class = ReviewSerializer
    pagination_class = StandardPagination
    def get_queryset(self):
        qs = Review.objects.select_related('booking__service')
        status = self.request.query_params.get('status')
        if status:
            if status not in dict(REVIEW_STATES): raise serializers.ValidationError({'status':'Unknown review status.'})
            qs = qs.filter(status=status)
        search = self.request.query_params.get('search','').strip()[:160]
        if search: qs = qs.filter(Q(booking__reference__icontains=search)|Q(booking__service__name__icontains=search)|Q(comment__icontains=search))
        return qs

@method_decorator(never_cache, name='dispatch')
class ModerateReview(ManagerBase, APIView):
    def post(self, request, pk):
        data = ModerationInput(data=request.data); data.is_valid(raise_exception=True)
        try: row = services.moderate_review(pk, request.user, **data.validated_data)
        except WorkflowError as exc: return conflict(exc)
        return Response(ReviewSerializer(row).data)

@method_decorator(never_cache, name='dispatch')
class PublicReviews(generics.GenericAPIView):
    permission_classes = [AllowAny]
    pagination_class = StandardPagination
    def get(self, request):
        qs = Review.objects.filter(status=PUBLISHED, booking__service__is_published=True).select_related('booking__service')
        service = request.query_params.get('service_id')
        if service:
            try: service = int(service)
            except ValueError: raise serializers.ValidationError({'service_id':'Invalid service ID.'})
            if service < 1: raise serializers.ValidationError({'service_id':'Invalid service ID.'})
            qs = qs.filter(booking__service_id=service)
        totals = qs.aggregate(review_count=Count('id'), average_rating=Avg('rating'))
        featured = request.query_params.get('featured')
        if featured not in (None,'true','false'): raise serializers.ValidationError({'featured':'Use true or false.'})
        if featured is not None: qs = qs.filter(is_featured=featured=='true')
        page = self.paginate_queryset(qs)
        response = self.get_paginated_response(PublicReviewSerializer(page, many=True).data)
        response.data['summary'] = totals
        return response

@method_decorator(never_cache, name='dispatch')
class TechnicianReport(ManagerBase, generics.GenericAPIView):
    pagination_class = StandardPagination
    def get(self, request):
        # Subquery avoids duplicate role joins. Each completion membership is unique.
        qs = User.objects.filter(Q(pk__in=User.objects.filter(is_staff=True, is_superuser=False, groups__name='Technician').values('pk')) | Q(pk__in=User.objects.filter(completed_bookings__isnull=False).values('pk')))
        search = request.query_params.get('search','').strip()[:160]
        if search: qs = qs.filter(Q(first_name__icontains=search)|Q(last_name__icontains=search)|Q(phone_number__icontains=search))
        qs = qs.annotate(completed_count=Count('completed_bookings'),
                         review_count=Count('completed_bookings', filter=Q(completed_bookings__booking__review__isnull=False)),
                         average_rating=Avg('completed_bookings__booking__review__rating')).order_by('first_name','last_name','id')
        page = self.paginate_queryset(qs)
        return self.get_paginated_response([{'technician_id':u.pk,'name':technician_name(u),'is_active':u.is_active,
            'completed_count':u.completed_count,'review_count':u.review_count,'average_rating':u.average_rating} for u in page])

def complaint_query():
    return Complaint.objects.select_related('service','booking','customer')

def complaint_filters(request, qs, staff=False):
    state = request.query_params.get('status')
    if state:
        if state not in dict(COMPLAINT_STATES): raise serializers.ValidationError({'status':'Unknown complaint status.'})
        qs = qs.filter(status=state)
    if staff:
        archive = request.query_params.get('archived','false')
        if archive not in ('true','false','all'): raise serializers.ValidationError({'archived':'Use true, false or all.'})
        if archive != 'all': qs = qs.filter(archived_at__isnull=archive=='false')
        search = request.query_params.get('search','').strip()[:160]
        if search: qs = qs.filter(Q(reference__icontains=search)|Q(booking__reference__icontains=search)|Q(service__name__icontains=search)|Q(customer__phone_number__icontains=search)|Q(customer__first_name__icontains=search)|Q(customer__last_name__icontains=search))
    return qs

@method_decorator(never_cache, name='dispatch')
class MyComplaints(CustomerBase, generics.GenericAPIView):
    pagination_class = StandardPagination
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    def get(self, request):
        page = self.paginate_queryset(complaint_filters(request, complaint_query().filter(customer=request.user)))
        return self.get_paginated_response(ComplaintSerializer(page,many=True).data)
    def post(self, request):
        data = request.data
        if hasattr(data,'getlist'):
            if 'images' in data and len(data.getlist('images')) != len(request.FILES.getlist('images')):
                return Response({'detail':'Images must be uploaded as files.'},status=400)
            data = {k:data.get(k) for k in data if k!='images'} | {'images':request.FILES.getlist('images')}
        form = ComplaintInput(data=data); form.is_valid(raise_exception=True)
        try: row = services.create_complaint(request.user, **form.validated_data)
        except WorkflowError as exc: return conflict(exc)
        return Response(ComplaintDetailSerializer(row).data,status=201)

@method_decorator(never_cache, name='dispatch')
class StaffComplaints(ManagerBase, generics.ListAPIView):
    serializer_class = StaffComplaintSerializer
    pagination_class = StandardPagination
    def get_queryset(self): return complaint_filters(self.request, complaint_query(), staff=True)

class ComplaintDetail(APIView):
    staff = False
    def get(self, request, pk):
        qs = complaint_query().prefetch_related('attachments','responses','history')
        if not self.staff: qs = qs.filter(customer=request.user)
        row = get_object_or_404(qs,pk=pk)
        return Response(ComplaintDetailSerializer(row).data)

@method_decorator(never_cache, name='dispatch')
class MyComplaint(CustomerBase, ComplaintDetail): pass

@method_decorator(never_cache, name='dispatch')
class StaffComplaint(ManagerBase, ComplaintDetail):
    staff = True

class ComplaintReply(APIView):
    staff = False
    def post(self, request, pk):
        form = ReplyInput(data=request.data); form.is_valid(raise_exception=True)
        try: row = services.reply(pk, request.user, self.staff, **form.validated_data)
        except WorkflowError as exc: return conflict(exc)
        return Response(ComplaintDetailSerializer(row).data,status=201)

@method_decorator(never_cache, name='dispatch')
class MyComplaintReply(CustomerBase, ComplaintReply): pass

@method_decorator(never_cache, name='dispatch')
class StaffComplaintReply(ManagerBase, ComplaintReply):
    staff = True

@method_decorator(never_cache, name='dispatch')
class ComplaintStatus(ManagerBase, APIView):
    def post(self, request, pk):
        form = StatusInput(data=request.data); form.is_valid(raise_exception=True)
        try: row = services.change_status(pk, request.user, form.validated_data['status'])
        except WorkflowError as exc: return conflict(exc)
        return Response(ComplaintDetailSerializer(row).data)

@method_decorator(never_cache, name='dispatch')
class ComplaintArchive(ManagerBase, APIView):
    def post(self, request, pk):
        if request.data: return Response({'detail':'No fields expected.'},status=400)
        try: row = services.archive(pk, request.user)
        except WorkflowError as exc: return conflict(exc)
        return Response(ComplaintDetailSerializer(row).data)

@method_decorator(never_cache, name='dispatch')
class Attachment(APIView):
    def get(self, request, pk):
        qs = ComplaintAttachment.objects.select_related('complaint')
        if not manager(request.user):
            if not customer(request.user) or request.user.is_staff: raise Http404
            qs = qs.filter(complaint__customer=request.user)
        attachment = get_object_or_404(qs,pk=pk)
        try: f = attachment.image.open('rb')
        except FileNotFoundError: raise Http404
        response = FileResponse(f, content_type='image/jpeg', as_attachment=True, filename='complaint-photo.jpg')
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
