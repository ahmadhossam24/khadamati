"""Transactional projection of durable, committed booking/complaint events."""
import logging
from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.accounts.models import User
from apps.bookings.models import Booking, BookingEvent, TechnicianAssignment
from apps.bookings.assignment_services import is_technician
from apps.bookings.views import customer, manager
from apps.bookings.workflow import STATUSES
from apps.feedback.models import Complaint, ComplaintEvent
from apps.feedback.workflow import COMPLAINT_STATES
from apps.opportunities.models import OpportunityEvent,AdvertisementRequest,TechnicianApplication
from apps.opportunities.services import active_ads,activate_due
from apps.support.models import SupportEvent, Conversation
from apps.support.services import agents, staff as support_staff, owner_role
from .models import Notification
from apps.realtime.events import notifications_changed

logger = logging.getLogger(__name__)
BOOKING_KINDS = ('booking.created','booking.status_changed','booking.technician_assigned','booking.technician_unassigned')
COMPLAINT_KINDS = ('complaint.created','complaint.replied','complaint.status_changed')
OPPORTUNITY_KINDS = ('advertisement.requested','advertisement.available','application.submitted')
SUPPORT_KINDS = ('support.opened','support.message','support.booking_linked','support.status_changed','support.assigned')
SOURCES = {'support':(SupportEvent,SUPPORT_KINDS),'booking': (BookingEvent, BOOKING_KINDS), 'complaint': (ComplaintEvent, COMPLAINT_KINDS), 'opportunity':(OpportunityEvent,OPPORTUNITY_KINDS)}
BOOKING_LABELS = dict(STATUSES)
COMPLAINT_LABELS = dict(COMPLAINT_STATES)

def manager_ids():
    # Match Manager portal permission (including superusers and direct grants).
    # DISTINCT avoids duplicate delivery for accounts with multiple matching grants.
    return list(User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) |
        Q(user_permissions__content_type__app_label='accounts', user_permissions__codename='access_manager_portal') |
        Q(groups__permissions__content_type__app_label='accounts', groups__permissions__codename='access_manager_portal')
    ).order_by().values_list('pk',flat=True).distinct())

def customer_ids(user_id):
    if user_id is None:
        return []
    user = User.objects.filter(pk=user_id,is_active=True,is_staff=False).first()
    return [user.pk] if user and customer(user) else []

def technician_ids(user_id):
    if not isinstance(user_id,int) or isinstance(user_id,bool):
        return []
    user = User.objects.filter(pk=user_id,is_active=True).first()
    return [user.pk] if user and is_technician(user) else []

def project(source, event):
    """Return recipients and a fixed, non-sensitive message from a trusted event.
    Never copy descriptions, names, contact information or arbitrary URLs.
    """
    kind, payload = event.kind, getattr(event,"payload",{})
    if source == 'booking':
        booking = event.booking
        if kind == 'booking.created':
            return manager_ids(), 'staff_booking', booking.pk, 'New booking', 'A new maintenance request was submitted.'
        if kind == 'booking.status_changed':
            label = BOOKING_LABELS[payload['status']]
            return customer_ids(booking.customer_id), 'customer_booking', booking.pk, 'Booking status updated', f'Your booking changed to {label}.'
        if kind in ('booking.technician_assigned','booking.technician_unassigned'):
            assigned = kind == 'booking.technician_assigned'
            return (technician_ids(payload['technician_id']), 'technician_booking', booking.pk,
                    'New assignment' if assigned else 'Assignment removed',
                    'A booking was assigned to you.' if assigned else 'A booking assignment was removed.')
    elif source == 'complaint':
        complaint = event.complaint
        if kind == 'complaint.created':
            return manager_ids(), 'staff_complaint', complaint.pk, 'New complaint', 'A customer submitted a complaint.'
        if kind == 'complaint.replied':
            if payload['staff']:
                return customer_ids(complaint.customer_id), 'customer_complaint', complaint.pk, 'Complaint response', 'Staff replied to your complaint.'
            return manager_ids(), 'staff_complaint', complaint.pk, 'Complaint follow-up', 'A customer replied to a complaint.'
        if kind == 'complaint.status_changed':
            label = COMPLAINT_LABELS[payload['status']]
            return customer_ids(complaint.customer_id), 'customer_complaint', complaint.pk, 'Complaint status updated', f'Your complaint changed to {label}.'
    elif source == 'opportunity':
        if kind == 'advertisement.requested':
            return manager_ids(),'staff_ad_request',event.ad_request_id,'New advertisement request','An advertiser submitted a request.'
        if kind == 'application.submitted':
            return manager_ids(),'staff_application',event.application_id,'New technician application','A candidate applied to work or train.'
        if kind == 'advertisement.available':
            recipients=[]
            # Avoid sending a stale publication if it was already withdrawn/expired before processing.
            if active_ads().filter(pk=event.advertisement_id).exists():
                recipients=list(User.objects.filter(is_active=True,is_staff=False).filter(
                    Q(user_permissions__content_type__app_label='accounts',user_permissions__codename='access_customer_portal')|
                    Q(groups__permissions__content_type__app_label='accounts',groups__permissions__codename='access_customer_portal')
                ).order_by().distinct().values_list('pk',flat=True))
            return recipients,'public_advertisement',event.advertisement_id,'New advertisement','A new advertisement is available on FIXPRO.'
    elif source == 'support':
        c=event.conversation
        if kind=='support.assigned':
            recipients=list(agents().filter(pk=payload['agent_id'],pk__in=[c.assigned_to_id]).values_list('pk',flat=True))
            return recipients,'staff_support',c.pk,'Support assignment','A conversation was assigned to you.'
        if kind=='support.status_changed' or (kind=='support.message' and payload['side']=='staff'):
            recipients=customer_ids(c.customer_id)
            return recipients,'customer_support',c.pk,'Support update','Support updated your conversation.'
        assigned=list(agents().filter(pk=c.assigned_to_id).values_list('pk',flat=True))
        recipients=assigned or list(agents().values_list('pk',flat=True))+manager_ids()
        title={'support.opened':'New support conversation','support.booking_linked':'Booking linked','support.message':'New customer message'}[kind]
        return recipients,'staff_support',c.pk,title,'A customer updated a support conversation.'
    raise ValueError('Unsupported event kind')

def deliver(source, event, recipient_ids, target_type, target_id, title, message):
    """Reusable idempotent fan-out. Caller must be inside the event-processing transaction."""
    recipient_ids=sorted(set(recipient_ids))
    Notification.objects.bulk_create([
        Notification(recipient_id=pk,event_source=source,event_id=event.pk,kind=event.kind,
                     target_type=target_type,target_id=target_id,title=title,message=message,
                     occurred_at=event.created_at)
        for pk in recipient_ids
    ],ignore_conflicts=True,batch_size=500)
    notifications_changed(recipient_ids)

def ready(queryset, now):
    return queryset.filter(processed_at__isnull=True).filter(Q(next_attempt_at__isnull=True)|Q(next_attempt_at__lte=now))

@transaction.atomic
def process_event(source, event_id):
    model,kinds = SOURCES[source]
    event = ready(model.objects.filter(kind__in=kinds,pk=event_id),timezone.now()).select_for_update(skip_locked=True).first()
    if event is None:
        return False
    deliver(source,event,*project(source,event))
    # Recipient rows and acknowledgement commit together. Failure rolls back both.
    event.processed_at=timezone.now()
    event.next_attempt_at=None
    event.save(update_fields=['processed_at','next_attempt_at'])
    return True

@transaction.atomic
def note_failure(source,event_id):
    model,_ = SOURCES[source]
    row = ready(model.objects.filter(pk=event_id),timezone.now()).select_for_update(skip_locked=True).first()
    if row is None:
        return
    row.attempt_count+=1
    row.next_attempt_at=timezone.now()+timedelta(seconds=min(300,2**min(row.attempt_count,9)))
    row.save(update_fields=['attempt_count','next_attempt_at'])

def process_batch(limit=100):
    """Process at most limit ready events per source, without blocking other workers."""
    activate_due(limit)
    processed=failed=0
    for source,(model,kinds) in SOURCES.items():
        ids=list(ready(model.objects.filter(kind__in=kinds),timezone.now()).order_by('created_at','id').values_list('pk',flat=True)[:limit])
        for event_id in ids:
            try:
                processed+=int(process_event(source,event_id))
            except Exception as exc:
                failed+=1
                # Do not log payloads, message content, or private customer information.
                logger.error('Notification event %s/%s failed (%s); retry scheduled.',source,event_id,type(exc).__name__)
                note_failure(source,event_id)
    return processed,failed

def target_links(user, rows):
    """Check current domain authorization, not the permission at delivery time.
    Fixed internal routes only. Removed assignments / changed roles have no open link.
    """
    by_type={}
    for row in rows:
        by_type.setdefault(row.target_type,set()).add(row.target_id)
    allowed={}
    if manager(user):
        if by_type.get('staff_booking'):
            allowed['staff_booking']=set(Booking.objects.filter(pk__in=by_type['staff_booking']).values_list('pk',flat=True))
        if by_type.get('staff_complaint'):
            allowed['staff_complaint']=set(Complaint.objects.filter(pk__in=by_type['staff_complaint']).values_list('pk',flat=True))
        if by_type.get('staff_ad_request'):
            allowed['staff_ad_request']=set(AdvertisementRequest.objects.filter(pk__in=by_type['staff_ad_request']).values_list('pk',flat=True))
        if by_type.get('staff_application'):
            allowed['staff_application']=set(TechnicianApplication.objects.filter(pk__in=by_type['staff_application']).values_list('pk',flat=True))
    if customer(user) and not user.is_staff:
        if by_type.get('public_advertisement'):
            allowed['public_advertisement']=set(active_ads().filter(pk__in=by_type['public_advertisement']).values_list('pk',flat=True))
        if by_type.get('customer_booking'):
            allowed['customer_booking']=set(Booking.objects.filter(pk__in=by_type['customer_booking'],customer=user).values_list('pk',flat=True))
        if by_type.get('customer_complaint'):
            allowed['customer_complaint']=set(Complaint.objects.filter(pk__in=by_type['customer_complaint'],customer=user).values_list('pk',flat=True))
    if by_type.get('technician_booking') and is_technician(user):
        allowed['technician_booking']=set(TechnicianAssignment.objects.filter(booking_id__in=by_type['technician_booking'],technician=user,unassigned_at__isnull=True).values_list('booking_id',flat=True))
    if support_staff(user) and by_type.get('staff_support'):
        allowed['staff_support']=set(Conversation.objects.filter(pk__in=by_type['staff_support']).values_list('pk',flat=True))
    if owner_role(user) and by_type.get('customer_support'):
        allowed['customer_support']=set(Conversation.objects.filter(pk__in=by_type['customer_support'],customer=user).values_list('pk',flat=True))
    return {row.pk: (f'/support/conversations/{row.target_id}/' if row.target_type in ('staff_support','customer_support') else f'/notifications/target/{row.target_type}/{row.target_id}/')
            if row.target_id in allowed.get(row.target_type,set()) else None for row in rows}
