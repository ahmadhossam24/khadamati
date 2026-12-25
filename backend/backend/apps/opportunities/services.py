from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from apps.catalog.models import Service
from apps.bookings.services import WorkflowError
from .models import Advertisement,AdvertisementRequest,TechnicianApplication,OpportunityEvent
from .workflow import request_transition,application_transition,is_available

def active_ads(qs=None,now=None):
    if qs is None: qs=Advertisement.objects.all()
    now=now or timezone.now()
    return qs.filter(status='published',starts_at__lte=now).filter(Q(ends_at__isnull=True)|Q(ends_at__gt=now))

def save_upload(row,field,upload,saved):
    if upload:
        f=getattr(row,field)
        f.save(upload.name,upload,save=False)
        saved.append((f.storage,f.name))

def cleanup(saved):
    for storage,name in saved: storage.delete(name)

def submit_request(actor,**data):
    saved=[]
    try:
        with transaction.atomic():
            upload=data.pop('image',None)
            row=AdvertisementRequest(applicant=actor,**data)
            save_upload(row,'image',upload,saved)
            row.save()
            OpportunityEvent.objects.create(kind='advertisement.requested',ad_request=row)
        return row
    except Exception:
        cleanup(saved);raise

def submit_application(actor,**data):
    saved=[]
    try:
        with transaction.atomic():
            upload=data.pop('cv',None)
            sid=data.pop('service_id',None)
            service=None
            if sid is not None:
                service=Service.objects.select_for_update().filter(pk=sid,is_published=True).first()
                if service is None: raise ValidationError({'service_id':'Choose a published website service.'})
            other=data.get('other_field','')
            if bool(service)==bool(other): raise ValidationError('Choose one field.')
            row=TechnicianApplication(applicant=actor,service=service,field_name=service.name if service else other,**data)
            save_upload(row,'cv',upload,saved)
            row.save()
            OpportunityEvent.objects.create(kind='application.submitted',application=row)
        return row
    except Exception:
        cleanup(saved);raise

@transaction.atomic
def decide(model,pk,actor,status,decision_note):
    row=get_object_or_404(model.objects.select_for_update(),pk=pk)
    allowed=request_transition if model is AdvertisementRequest else application_transition
    if not allowed(row.status,status): raise WorkflowError('This status transition is not allowed.')
    row.status=status
    row.decision_note=decision_note
    row.reviewed_by=actor;row.reviewed_at=timezone.now()
    row.save(update_fields=['status','decision_note','reviewed_by','reviewed_at'])
    return row

def record_availability(ad,now=None):
    """Caller holds advertisement row lock (or created row) in a transaction."""
    now=now or timezone.now()
    if ad.first_available_at is not None or not is_available(ad.status,ad.starts_at,ad.ends_at,now):
        return False
    ad.first_available_at=now
    ad.save(update_fields=['first_available_at'])
    OpportunityEvent.objects.create(kind='advertisement.available',advertisement=ad)
    return True

def save_ad(pk=None,**data):
    saved=[]
    try:
        with transaction.atomic():
            ad=get_object_or_404(Advertisement.objects.select_for_update(),pk=pk) if pk else Advertisement()
            upload=data.pop('image',None);remove=data.pop('remove_image',False)
            if upload and remove: raise ValidationError({'image':'Choose replace or remove, not both.'})
            if 'request_id' in data:
                r_id=data.pop('request_id')
                if pk and r_id!=ad.request_id: raise ValidationError({'request_id':'The original request link cannot be changed.'})
                if r_id is not None:
                    r=AdvertisementRequest.objects.select_for_update().filter(pk=r_id,status='approved').first()
                    if r is None: raise ValidationError({'request_id':'Only an approved request can be linked.'})
                    if Advertisement.objects.filter(request=r).exclude(pk=ad.pk).exists(): raise WorkflowError('This request already has an advertisement.')
                    ad.request=r
            for key,value in data.items(): setattr(ad,key,value)
            if ad.ends_at is not None and ad.ends_at<=ad.starts_at:
                raise ValidationError({'ends_at':'End must be later than start.'})
            if upload: save_upload(ad,'image',upload,saved)
            elif remove: ad.image=''
            # Keep old files for retention instead of deleting before transaction commit.
            ad.save()
            record_availability(ad)
        return ad
    except Exception:
        cleanup(saved);raise

@transaction.atomic
def set_ad_status(pk,status):
    ad=get_object_or_404(Advertisement.objects.select_for_update(),pk=pk)
    if status=='published' and ad.ends_at is not None and ad.ends_at<=timezone.now():
        raise WorkflowError('Set a future end date or remove the expired end date before publishing.')
    ad.status=status
    ad.save(update_fields=['status','updated_at'])
    record_availability(ad)
    return ad

def activate_due(limit=100):
    """Scheduled publication detection, safe for multiple notification workers."""
    with transaction.atomic():
        now=timezone.now()
        due=list(active_ads(now=now).filter(first_available_at__isnull=True).select_for_update(skip_locked=True).order_by('starts_at','id')[:limit])
        for ad in due: record_availability(ad,now)
        return len(due)
