import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from .workflow import REQUEST_STATES, APPLICATION_STATES, AD_STATES, APPLICATION_TYPES

def ad_reference():
    return 'AD-' + uuid.uuid4().hex.upper()

def application_reference():
    return 'AP-' + uuid.uuid4().hex.upper()

class AdvertisementRequest(models.Model):
    reference=models.CharField(max_length=35,unique=True,default=ad_reference,editable=False)
    applicant=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='advertisement_requests')
    name=models.CharField(max_length=160)
    phone=models.CharField(max_length=16)
    email=models.EmailField(blank=True)
    business_name=models.CharField(max_length=160,blank=True)
    description=models.TextField(max_length=5000)
    image=models.ImageField(upload_to='advertisement_request_private/',blank=True)
    status=models.CharField(max_length=15,choices=REQUEST_STATES,default='pending')
    decision_note=models.CharField(max_length=1000,blank=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='advertisement_requests_reviewed')
    reviewed_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['-created_at','-id']
        indexes=[models.Index(fields=['status','-created_at'],name='ad_request_status_created_idx')]
        constraints=[models.CheckConstraint(condition=models.Q(status__in=[v for v,_ in REQUEST_STATES]),name='ad_request_status_valid')]

class Advertisement(models.Model):
    request=models.OneToOneField(AdvertisementRequest,on_delete=models.PROTECT,null=True,blank=True,related_name='advertisement')
    title=models.CharField(max_length=160)
    description=models.TextField(max_length=3000)
    image=models.ImageField(upload_to='advertisements/',blank=True)
    destination_url=models.URLField(max_length=500,blank=True)
    status=models.CharField(max_length=15,choices=AD_STATES,default='draft')
    starts_at=models.DateTimeField(default=timezone.now)
    ends_at=models.DateTimeField(null=True,blank=True)
    first_available_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=['-starts_at','-id']
        indexes=[models.Index(fields=['status','starts_at'],name='ad_status_start_idx')]
        constraints=[
            models.CheckConstraint(condition=models.Q(status__in=[v for v,_ in AD_STATES]),name='ad_status_valid'),
            models.CheckConstraint(condition=models.Q(ends_at__isnull=True)|models.Q(ends_at__gt=models.F('starts_at')),name='ad_schedule_valid'),
        ]

class TechnicianApplication(models.Model):
    reference=models.CharField(max_length=35,unique=True,default=application_reference,editable=False)
    applicant=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='technician_applications')
    name=models.CharField(max_length=160)
    phone=models.CharField(max_length=16)
    cv=models.FileField(upload_to='application_cv_private/',blank=True)
    application_type=models.CharField(max_length=10,choices=APPLICATION_TYPES)
    service=models.ForeignKey('catalog.Service',on_delete=models.PROTECT,null=True,blank=True,related_name='technician_applications')
    other_field=models.CharField(max_length=160,blank=True)
    field_name=models.CharField(max_length=160)
    notes=models.TextField(max_length=3000,blank=True)
    status=models.CharField(max_length=15,choices=APPLICATION_STATES,default='pending')
    decision_note=models.CharField(max_length=1000,blank=True)
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='technician_applications_reviewed')
    reviewed_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=['-created_at','-id']
        indexes=[models.Index(fields=['status','-created_at'],name='application_status_created_idx')]
        constraints=[
            models.CheckConstraint(condition=models.Q(status__in=[v for v,_ in APPLICATION_STATES]),name='application_valid_status'),
            models.CheckConstraint(condition=models.Q(application_type__in=[v for v,_ in APPLICATION_TYPES]),name='application_valid_type'),
            models.CheckConstraint(condition=(models.Q(service__isnull=False,other_field='')| (models.Q(service__isnull=True)&~models.Q(other_field=''))),name='application_field_choice'),
        ]

class OpportunityEvent(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    kind=models.CharField(max_length=40)
    ad_request=models.OneToOneField(AdvertisementRequest,on_delete=models.PROTECT,null=True,blank=True,related_name='submission_event')
    advertisement=models.OneToOneField(Advertisement,on_delete=models.PROTECT,null=True,blank=True,related_name='availability_event')
    application=models.OneToOneField(TechnicianApplication,on_delete=models.PROTECT,null=True,blank=True,related_name='submission_event')
    created_at=models.DateTimeField(auto_now_add=True)
    processed_at=models.DateTimeField(null=True,blank=True)
    attempt_count=models.PositiveIntegerField(default=0)
    next_attempt_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        indexes=[models.Index(fields=['created_at','id'],condition=models.Q(processed_at__isnull=True),name='opportunity_event_pending_idx')]
        constraints=[models.CheckConstraint(condition=(
            models.Q(kind='advertisement.requested',ad_request__isnull=False,advertisement__isnull=True,application__isnull=True)|
            models.Q(kind='advertisement.available',ad_request__isnull=True,advertisement__isnull=False,application__isnull=True)|
            models.Q(kind='application.submitted',ad_request__isnull=True,advertisement__isnull=True,application__isnull=False)
        ),name='opportunity_event_target')]
