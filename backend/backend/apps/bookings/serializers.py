from django.utils import timezone
from rest_framework import serializers
from apps.accounts.serializers import PhoneField
from apps.catalog.media import clean_image
from .models import Booking, BookingAttachment, BookingStatusHistory
from .workflow import STATUSES, assignment_display_source
from .assignment_serializers import technician_name

class CreateBookingSerializer(serializers.Serializer):
    service_id = serializers.IntegerField(min_value=1)
    customer_name = serializers.CharField(max_length=160)
    contact_phone = PhoneField(max_length=40)
    contact_email = serializers.EmailField(required=False, allow_blank=True, default='')
    address = serializers.CharField(max_length=1000)
    description = serializers.CharField(max_length=5000)
    preferred_date = serializers.DateField(required=False, allow_null=True)
    images = serializers.ListField(child=serializers.FileField(), required=False, max_length=5, default=list, write_only=True)
    def validate_preferred_date(self, value):
        if value and value < timezone.localdate():
            raise serializers.ValidationError('Preferred date cannot be in the past (UTC).')
        return value
    def validate_images(self, value):
        if sum(f.size for f in value) > 8 * 1024 * 1024:
            raise serializers.ValidationError('Combined photos must be at most 8 MB.')
        try: return [clean_image(image) for image in value]
        except ValueError as exc: raise serializers.ValidationError(str(exc))

class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingStatusHistory
        fields = ['id','previous_status','new_status','reason','created_at']

class StaffHistorySerializer(HistorySerializer):
    class Meta(HistorySerializer.Meta):
        fields = HistorySerializer.Meta.fields + ['changed_by_id']

class AttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    def get_url(self,obj): return f'/api/v1/bookings/attachments/{obj.pk}/'
    class Meta:
        model = BookingAttachment
        fields = ['id','url','created_at']

class BookingSerializer(serializers.ModelSerializer):
    technicians = serializers.SerializerMethodField()
    def get_technicians(self,obj):
        if assignment_display_source(obj.status) == 'completion':
            rows = obj.completion_technicians.all()
        else:
            # Use prefetched history where available; no phone, actor or audit fields
            # are exposed in the public-facing customer representation.
            rows = obj.current_assignments if hasattr(obj, 'current_assignments') else obj.assignments.filter(unassigned_at__isnull=True).select_related('technician')
        return [{'id':row.technician_id,'name':technician_name(row.technician)} for row in rows]

    service_name = serializers.CharField(source='service.name')
    service_slug = serializers.CharField(source='service.slug')
    is_guest = serializers.SerializerMethodField()
    status_label = serializers.CharField(source='get_status_display')
    attachments = AttachmentSerializer(many=True)
    def get_is_guest(self,obj): return obj.customer_id is None
    class Meta:
        model = Booking
        fields = ['id','reference','service_id','service_name','service_slug','customer_name','contact_phone','contact_email','address','description','status','status_label','preferred_date','scheduled_at','completed_at','canceled_at','cancellation_reason','created_at','updated_at','is_guest','attachments','technicians']

class StaffBookingSerializer(BookingSerializer):
    class Meta(BookingSerializer.Meta):
        fields = BookingSerializer.Meta.fields + ['customer_id']

class TransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=STATUSES)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=1000, default='')

class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=1000, default='')

class ScheduleSerializer(serializers.Serializer):
    scheduled_at = serializers.DateTimeField(allow_null=True)
    def validate_scheduled_at(self,value):
        if value and value < timezone.now(): raise serializers.ValidationError('Appointment cannot be in the past.')
        return value

class TechnicianBookingSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service.name')
    status_label = serializers.CharField(source='get_status_display')
    attachments = AttachmentSerializer(many=True)
    class Meta:
        model = Booking
        fields = ['id','reference','service_name','customer_name','contact_phone','address','description','status','status_label','preferred_date','scheduled_at','completed_at','created_at','attachments']
