from django.db import transaction
from django.utils import timezone
from apps.catalog.models import Service
from .models import Booking, BookingAttachment, BookingEvent, BookingStatusHistory
from .workflow import allowed_transition, FINISHED, CANCELED

class WorkflowError(Exception):
    pass

def record_event(booking, kind, **payload):
    BookingEvent.objects.create(booking=booking, kind=kind, payload=payload)

def create_booking(*, customer, service_id, images, **data):
    saved_files = []
    try:
        with transaction.atomic():
            service = Service.objects.select_for_update().filter(pk=service_id, is_published=True).first()
            if not service:
                raise WorkflowError('Service is unavailable.')
            booking = Booking.objects.create(customer=customer, service=service, **data)
            for image in images:
                attachment = BookingAttachment(booking=booking)
                attachment.image.save(image.name, image, save=False)
                saved_files.append((attachment.image.storage, attachment.image.name))
                attachment.save()
            BookingStatusHistory.objects.create(booking=booking, new_status=booking.status, changed_by=customer)
            record_event(booking, 'booking.created', status=booking.status)
        return booking
    except Exception:
        for storage, name in saved_files:
            storage.delete(name)
        raise

@transaction.atomic
def transition_booking(booking_id, actor, target, reason='', *, manager=False):
    query = Booking.objects.select_for_update()
    if not manager:
        query = query.filter(customer=actor)
    booking = query.get(pk=booking_id)
    if not allowed_transition(booking.status, target, manager=manager):
        raise WorkflowError('This status transition is not allowed.')
    previous = booking.status
    booking.status = target
    now = timezone.now()
    if target == FINISHED:
        booking.completed_at = now
        from .assignment_services import capture_completion_team
        capture_completion_team(booking, now)
    if target == CANCELED:
        booking.canceled_at = now
        booking.cancellation_reason = reason
        from .assignment_services import release_canceled_team
        release_canceled_team(booking, actor)
    booking.save()
    BookingStatusHistory.objects.create(booking=booking, previous_status=previous, new_status=target, changed_by=actor, reason=reason)
    record_event(booking, 'booking.status_changed', previous_status=previous, status=target)
    return booking

@transaction.atomic
def schedule_booking(booking_id, scheduled_at):
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if booking.status in (FINISHED, CANCELED):
        raise WorkflowError('Terminal bookings cannot be rescheduled.')
    booking.scheduled_at = scheduled_at
    booking.save(update_fields=['scheduled_at', 'updated_at'])
    return booking
