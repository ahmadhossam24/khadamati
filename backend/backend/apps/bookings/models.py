import uuid
from django.conf import settings
from django.db import models
from .workflow import STATUSES, UNDER_REVIEW, FINISHED, CANCELED

def new_reference():
    return 'FP-' + uuid.uuid4().hex.upper()

class Booking(models.Model):
    reference = models.CharField(max_length=35, unique=True, default=new_reference, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='bookings')
    service = models.ForeignKey('catalog.Service', on_delete=models.PROTECT, related_name='bookings')
    customer_name = models.CharField(max_length=160)
    contact_phone = models.CharField(max_length=16)
    contact_email = models.EmailField(blank=True)
    address = models.CharField(max_length=1000)
    description = models.TextField(max_length=5000)
    status = models.CharField(max_length=20, choices=STATUSES, default=UNDER_REVIEW)
    preferred_date = models.DateField(null=True, blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['customer', '-created_at'], name='booking_customer_created_idx'),
                   models.Index(fields=['status', '-created_at'], name='booking_status_created_idx')]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=[s for s, _ in STATUSES]), name='booking_valid_status'),
            models.CheckConstraint(condition=(models.Q(status=FINISHED, completed_at__isnull=False) | (~models.Q(status=FINISHED) & models.Q(completed_at__isnull=True))), name='booking_completed_consistent'),
            models.CheckConstraint(condition=(models.Q(status=CANCELED, canceled_at__isnull=False) | (~models.Q(status=CANCELED) & models.Q(canceled_at__isnull=True))), name='booking_canceled_consistent'),
            models.CheckConstraint(condition=models.Q(contact_phone__regex=r'^[+][1-9][0-9]{1,14}$'), name='booking_phone_shape'),
        ]

class BookingAttachment(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='attachments')
    # Private media, served exclusively by permission-checked views.
    image = models.ImageField(upload_to='booking_private/')
    created_at = models.DateTimeField(auto_now_add=True)

class BookingStatusHistory(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='history')
    previous_status = models.CharField(max_length=20, choices=STATUSES, blank=True)
    new_status = models.CharField(max_length=20, choices=STATUSES)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    reason = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['created_at', 'id']

class BookingEvent(models.Model):
    # Durable transactional outbox; Stage 5 will consume these events.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='events')
    kind = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["created_at", "id"], condition=models.Q(processed_at__isnull=True), name="booking_event_pending_idx")]

class TechnicianAssignment(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='assignments')
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='technician_assignments')
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='assignments_created')
    assigned_at = models.DateTimeField(auto_now_add=True)
    unassigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='assignments_ended')
    unassigned_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['assigned_at', 'id']
        indexes = [models.Index(fields=['technician', 'unassigned_at'], name='assignment_tech_active_idx')]
        constraints = [
            models.UniqueConstraint(fields=['booking', 'technician'], condition=models.Q(unassigned_at__isnull=True), name='unique_active_tech_assignment'),
            models.CheckConstraint(condition=(models.Q(unassigned_at__isnull=True, unassigned_by__isnull=True) | models.Q(unassigned_at__isnull=False, unassigned_by__isnull=False)), name='assignment_end_consistent'),
            models.CheckConstraint(condition=(models.Q(unassigned_at__isnull=True) | models.Q(unassigned_at__gte=models.F('assigned_at'))), name='assignment_end_after_start'),
        ]

class CompletionTechnician(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name='completion_technicians')
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='completed_bookings')
    captured_at = models.DateTimeField()
    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['booking', 'technician'], name='unique_booking_completion_tech')]
