from django.db import transaction
from django.utils import timezone
from django.shortcuts import get_object_or_404
from apps.bookings.models import Booking
from apps.bookings.services import WorkflowError
from apps.catalog.models import Service
from .models import Review, Complaint, ComplaintAttachment, ComplaintResponse, ComplaintHistory, ComplaintEvent
from .workflow import PENDING, RESOLVED, can_review, complaint_transition

@transaction.atomic
def save_review(booking_id, actor, rating, comment, version):
    booking = get_object_or_404(Booking.objects.select_for_update(), pk=booking_id, customer=actor)
    if not can_review(booking.status, booking.customer_id, actor.pk):
        raise WorkflowError('Only your finished bookings can be reviewed.')
    review = Review.objects.select_for_update().filter(booking=booking).first()
    if review is None:
        if version != 0: raise WorkflowError('Review changed. Reload before submitting.')
        return Review.objects.create(booking=booking, rating=rating, comment=comment), True
    if version != review.version:
        raise WorkflowError('Review changed. Reload before submitting.')
    review.rating, review.comment = rating, comment
    review.status, review.is_featured = PENDING, False
    review.moderated_by, review.moderated_at = None, None
    review.version += 1
    review.save()
    return review, False

@transaction.atomic
def moderate_review(pk, actor, status, is_featured, version):
    review = get_object_or_404(Review.objects.select_for_update(), pk=pk)
    if version != review.version:
        raise WorkflowError('Review changed. Reload before moderating.')
    review.status, review.is_featured = status, is_featured
    review.moderated_by, review.moderated_at = actor, timezone.now()
    review.version += 1
    review.save()
    return review

def event(complaint, kind, **payload):
    ComplaintEvent.objects.create(complaint=complaint, kind=kind, payload=payload)

def create_complaint(actor, description, images, booking_id=None, service_id=None):
    saved = []
    try:
        with transaction.atomic():
            booking = None
            if booking_id:
                booking = get_object_or_404(Booking.objects.select_for_update(), pk=booking_id, customer=actor)
                if service_id and service_id != booking.service_id:
                    raise WorkflowError('Service does not match the booking.')
                # A historical booking remains eligible even if its service is unpublished.
                service_id = booking.service_id
            else:
                get_object_or_404(Service.objects.select_for_update(), pk=service_id, is_published=True)
            row = Complaint.objects.create(customer=actor, booking=booking, service_id=service_id, description=description)
            for image in images:
                attachment = ComplaintAttachment(complaint=row)
                attachment.image.save(image.name, image, save=False)
                saved.append((attachment.image.storage, attachment.image.name))
                attachment.save()
            ComplaintHistory.objects.create(complaint=row, new_status=row.status, changed_by=actor)
            event(row, 'complaint.created', status=row.status)
        return row
    except Exception:
        for storage, name in saved: storage.delete(name)
        raise

def locked_complaint(pk, actor, staff):
    qs = Complaint.objects.select_for_update()
    if not staff: qs = qs.filter(customer=actor)
    return get_object_or_404(qs, pk=pk)

@transaction.atomic
def reply(pk, actor, staff, text):
    row = locked_complaint(pk, actor, staff)
    if row.status == RESOLVED: raise WorkflowError('This complaint is resolved.')
    response = ComplaintResponse.objects.create(complaint=row, author=actor, is_staff=staff, text=text)
    row.save(update_fields=['updated_at'])
    event(row, 'complaint.replied', response_id=response.pk, staff=staff)
    return row

@transaction.atomic
def change_status(pk, actor, target):
    row = locked_complaint(pk, actor, True)
    if not complaint_transition(row.status, target):
        raise WorkflowError('This complaint status transition is not allowed.')
    previous = row.status
    row.status = target
    row.save(update_fields=['status','updated_at'])
    ComplaintHistory.objects.create(complaint=row, previous_status=previous, new_status=target, changed_by=actor)
    event(row, 'complaint.status_changed', previous_status=previous, status=target)
    return row

@transaction.atomic
def archive(pk, actor):
    row = locked_complaint(pk, actor, True)
    if row.status != RESOLVED: raise WorkflowError('Resolve the complaint before archiving.')
    if row.archived_at is None:
        row.archived_at = timezone.now()
        row.save(update_fields=['archived_at','updated_at'])
    return row
