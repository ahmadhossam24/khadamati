import uuid
from urllib.parse import urlsplit
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from rest_framework import serializers
from apps.accounts.phones import normalize_phone
from apps.catalog.media import clean_image
from apps.feedback.serializers import StrictSerializer
from .models import Advertisement,AdvertisementRequest,TechnicianApplication
from .workflow import REQUEST_STATES,APPLICATION_STATES,APPLICATION_TYPES,AD_STATES,is_available
from django.utils import timezone

def phone(value):
    try: return normalize_phone(value)
    except DjangoValidationError as exc: raise serializers.ValidationError(exc.messages)

def image(value):
    try: return clean_image(value)
    except ValueError as exc: raise serializers.ValidationError(str(exc))

def cv_file(value):
    if value.size>5*1024*1024:
        raise serializers.ValidationError('CV must be at most 5 MB.')
    value.seek(0)
    raw=value.read(5*1024*1024+1)
    if len(raw)>5*1024*1024 or not raw.startswith(b'%PDF-') or not raw.rstrip().endswith(b'%%EOF'):
        raise serializers.ValidationError('Upload a PDF CV (maximum 5 MB).')
    return ContentFile(raw,name=f'{uuid.uuid4().hex}.pdf')

class AdRequestInput(StrictSerializer):
    name=serializers.CharField(max_length=160)
    phone=serializers.CharField(max_length=60)
    email=serializers.EmailField(required=False,allow_blank=True,default='')
    business_name=serializers.CharField(max_length=160,required=False,allow_blank=True,default='')
    description=serializers.CharField(max_length=5000)
    image=serializers.FileField(required=False)
    def validate_phone(self,v): return phone(v)
    def validate_image(self,v): return image(v)

class ApplicationInput(StrictSerializer):
    name=serializers.CharField(max_length=160)
    phone=serializers.CharField(max_length=60)
    cv=serializers.FileField(required=False)
    application_type=serializers.ChoiceField(choices=APPLICATION_TYPES)
    service_id=serializers.IntegerField(min_value=1,required=False,allow_null=True)
    other_field=serializers.CharField(max_length=160,allow_blank=True,required=False,default='')
    notes=serializers.CharField(max_length=3000,allow_blank=True,required=False,default='')
    def validate_phone(self,v): return phone(v)
    def validate_cv(self,v): return cv_file(v)
    def validate(self,data):
        if bool(data.get('service_id'))==bool(data.get('other_field')):
            raise serializers.ValidationError('Choose a website service or enter another field, not both.')
        return data

class AdRequestDecision(StrictSerializer):
    status=serializers.ChoiceField(choices=REQUEST_STATES)
    decision_note=serializers.CharField(max_length=1000,required=False,allow_blank=True,default='')

class ApplicationDecision(StrictSerializer):
    status=serializers.ChoiceField(choices=APPLICATION_STATES)
    decision_note=serializers.CharField(max_length=1000,required=False,allow_blank=True,default='')

class AdInput(StrictSerializer):
    request_id=serializers.IntegerField(min_value=1,allow_null=True,required=False)
    title=serializers.CharField(max_length=160)
    description=serializers.CharField(max_length=3000)
    image=serializers.FileField(required=False)
    destination_url=serializers.URLField(max_length=500,required=False,allow_blank=True,default='')
    starts_at=serializers.DateTimeField(required=False)
    ends_at=serializers.DateTimeField(required=False,allow_null=True)
    remove_image=serializers.BooleanField(required=False,default=False)
    def validate_image(self,v): return image(v)
    def validate_destination_url(self,v):
        if v:
            parsed=urlsplit(v)
            if parsed.scheme.lower() not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
                raise serializers.ValidationError('Use an HTTP or HTTPS destination without credentials.')
        return v

class AdStatusInput(StrictSerializer):
    status=serializers.ChoiceField(choices=[('published','Published'),('inactive','Inactive')])

class PublicAdvertisementSerializer(serializers.ModelSerializer):
    image_url=serializers.SerializerMethodField()
    def get_image_url(self,obj): return f'/api/v1/advertisements/{obj.pk}/image/' if obj.image else None
    class Meta:
        model=Advertisement
        fields=['id','title','description','image_url','destination_url','starts_at','ends_at']

class StaffAdvertisementSerializer(PublicAdvertisementSerializer):
    is_available=serializers.SerializerMethodField()
    request_reference=serializers.CharField(source='request.reference',allow_null=True)
    def get_image_url(self,obj): return f'/api/v1/staff/advertisements/{obj.pk}/image/' if obj.image else None
    def get_is_available(self,obj): return is_available(obj.status,obj.starts_at,obj.ends_at,timezone.now())
    class Meta(PublicAdvertisementSerializer.Meta):
        fields=PublicAdvertisementSerializer.Meta.fields+['status','request_id','request_reference','is_available','first_available_at','created_at','updated_at']

class AdRequestSerializer(serializers.ModelSerializer):
    image_url=serializers.SerializerMethodField()
    advertisement_id=serializers.SerializerMethodField()
    def get_image_url(self,obj): return f'/api/v1/staff/advertisement-requests/{obj.pk}/image/' if obj.image else None
    def get_advertisement_id(self,obj):
        return obj.advertisement.pk if hasattr(obj,'advertisement') else None
    class Meta:
        model=AdvertisementRequest
        fields=['id','reference','applicant_id','name','phone','email','business_name','description','image_url','status','decision_note','reviewed_at','reviewed_by_id','created_at','advertisement_id']

class ApplicationSerializer(serializers.ModelSerializer):
    cv_url=serializers.SerializerMethodField()
    def get_cv_url(self,obj): return f'/api/v1/staff/applications/{obj.pk}/cv/' if obj.cv else None
    class Meta:
        model=TechnicianApplication
        fields=['id','reference','applicant_id','name','phone','cv_url','application_type','service_id','other_field','field_name','notes','status','decision_note','reviewed_at','reviewed_by_id','created_at']
