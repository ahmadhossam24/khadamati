from collections.abc import Mapping
from rest_framework import serializers
from apps.catalog.media import clean_image
from .models import Review, Complaint, ComplaintResponse, ComplaintHistory
from .workflow import REVIEW_STATES, COMPLAINT_STATES, can_feature

class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            raise serializers.ValidationError({'non_field_errors':['Expected an object.']})
        if set(data) - set(self.fields):
            raise serializers.ValidationError({'non_field_errors':['Unexpected fields.']})
        return super().to_internal_value(data)

class ReviewInput(StrictSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=3000, allow_blank=True, default='')
    version = serializers.IntegerField(min_value=0)

class ModerationInput(StrictSerializer):
    status = serializers.ChoiceField(choices=REVIEW_STATES)
    is_featured = serializers.BooleanField()
    version = serializers.IntegerField(min_value=1)
    def validate(self, attrs):
        if not can_feature(attrs['status'], attrs['is_featured']):
            raise serializers.ValidationError('Only published reviews can be featured.')
        return attrs

class ReviewSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source='booking.reference')
    service_name = serializers.CharField(source='booking.service.name')
    class Meta:
        model = Review
        fields = ['id','booking_id','booking_reference','service_name','rating','comment','status','is_featured','version','created_at','updated_at','moderated_at']

class PublicReviewSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='booking.service.name')
    class Meta:
        model = Review
        fields = ['id','service_name','rating','comment','created_at']

class ComplaintInput(StrictSerializer):
    booking_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    service_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    description = serializers.CharField(max_length=5000)
    images = serializers.ListField(child=serializers.FileField(), max_length=5, required=False, default=list)
    def validate_images(self, uploads):
        if sum(f.size for f in uploads) > 8*1024*1024:
            raise serializers.ValidationError('Images must total at most 8 MB.')
        try:
            images = [clean_image(f) for f in uploads]
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))
        if sum(f.size for f in images) > 8*1024*1024:
            raise serializers.ValidationError('Processed images must total at most 8 MB.')
        return images
    def validate(self, attrs):
        if not attrs.get('booking_id') and not attrs.get('service_id'):
            raise serializers.ValidationError('Select a booking or service.')
        return attrs

class ReplyInput(StrictSerializer):
    text = serializers.CharField(max_length=5000)

class StatusInput(StrictSerializer):
    status = serializers.ChoiceField(choices=COMPLAINT_STATES)

class ComplaintResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintResponse
        fields = ['id','is_staff','text','created_at']

class ComplaintHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintHistory
        fields = ['id','previous_status','new_status','created_at']

class ComplaintSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service.name')
    booking_reference = serializers.CharField(source='booking.reference', default=None)
    status_label = serializers.CharField(source='get_status_display')
    class Meta:
        model = Complaint
        fields = ['id','reference','booking_id','booking_reference','service_id','service_name','description','status','status_label','created_at','updated_at','archived_at']

class StaffComplaintSerializer(ComplaintSerializer):
    customer_name = serializers.SerializerMethodField()
    contact_phone = serializers.CharField(source='customer.phone_number')
    def get_customer_name(self,obj):
        return obj.customer.get_full_name() or 'Customer'
    class Meta(ComplaintSerializer.Meta):
        fields = ComplaintSerializer.Meta.fields + ['customer_id','customer_name','contact_phone']

class ComplaintDetailSerializer(ComplaintSerializer):
    attachments = serializers.SerializerMethodField()
    responses = ComplaintResponseSerializer(many=True)
    history = ComplaintHistorySerializer(many=True)
    def get_attachments(self,obj):
        return [{'id':a.pk,'url':f'/api/v1/complaints/attachments/{a.pk}/'} for a in obj.attachments.all()]
    class Meta(ComplaintSerializer.Meta):
        fields = ComplaintSerializer.Meta.fields + ['attachments','responses','history']
