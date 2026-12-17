from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import BasePermission
from apps.accounts.permissions import PortalPermission
from apps.catalog.views import StandardPagination
from .models import Booking, TechnicianAssignment
from .assignment_services import technician_accounts, is_technician, add_assignment, remove_assignment, replace_assignment
from .assignment_serializers import TechnicianSerializer, AssignmentSerializer, CompletionSerializer, AddAssignmentSerializer, RemoveAssignmentSerializer, ReplaceAssignmentSerializer
from .serializers import TechnicianBookingSerializer
from .services import WorkflowError
from .views import filter_bookings

@method_decorator(never_cache, name='dispatch')
class Technicians(generics.ListAPIView):
    role = 'Manager'
    permission_classes = [PortalPermission]
    serializer_class = TechnicianSerializer
    pagination_class = StandardPagination
    def get_queryset(self):
        from django.db.models import Q
        qs = technician_accounts().order_by('first_name','last_name','id')
        search = self.request.query_params.get('search','').strip()[:150]
        if search:
            qs = qs.filter(Q(first_name__icontains=search)|Q(last_name__icontains=search)|Q(phone_number__icontains=search))
        return qs

@method_decorator(never_cache, name='dispatch')
class Assignments(APIView):
    role = 'Manager'
    permission_classes = [PortalPermission]
    def get(self,request,pk):
        booking = get_object_or_404(Booking,pk=pk)
        return Response({
            'assignments': AssignmentSerializer(booking.assignments.select_related('technician'),many=True).data,
            'completion_technicians': CompletionSerializer(booking.completion_technicians.select_related('technician'),many=True).data,
        })
    def post(self,request,pk):
        data = AddAssignmentSerializer(data=request.data); data.is_valid(raise_exception=True)
        try: row = add_assignment(pk,request.user,**data.validated_data)
        except Booking.DoesNotExist: raise Http404
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(AssignmentSerializer(row).data,status=201)

@method_decorator(never_cache, name='dispatch')
class AssignmentAction(APIView):
    role = 'Manager'
    permission_classes = [PortalPermission]
    action = 'remove'
    def post(self,request,pk,assignment_id):
        serializer = ReplaceAssignmentSerializer if self.action == 'replace' else RemoveAssignmentSerializer
        data = serializer(data=request.data); data.is_valid(raise_exception=True)
        action = replace_assignment if self.action == 'replace' else remove_assignment
        try: row = action(pk,assignment_id,request.user,**data.validated_data)
        except Booking.DoesNotExist: raise Http404
        except TechnicianAssignment.DoesNotExist: raise Http404
        except WorkflowError as exc: return Response({'detail':str(exc)},status=409)
        return Response(AssignmentSerializer(row).data)

class TechnicianPermission(BasePermission):
    def has_permission(self,request,view): return is_technician(request.user)

def technician_bookings(user):
    return Booking.objects.filter(assignments__technician=user, assignments__unassigned_at__isnull=True).select_related('service').prefetch_related('attachments')

@method_decorator(never_cache, name='dispatch')
class TechnicianBookings(generics.ListAPIView):
    permission_classes = [TechnicianPermission]
    serializer_class = TechnicianBookingSerializer
    pagination_class = StandardPagination
    def get_queryset(self):
        return filter_bookings(self.request,technician_bookings(self.request.user))

@method_decorator(never_cache, name='dispatch')
class TechnicianBooking(generics.RetrieveAPIView):
    permission_classes = [TechnicianPermission]
    serializer_class = TechnicianBookingSerializer
    def get_queryset(self): return technician_bookings(self.request.user)
