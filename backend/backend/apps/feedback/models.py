import uuid
from django.conf import settings
from django.db import models
from .workflow import REVIEW_STATES, PENDING, PUBLISHED, COMPLAINT_STATES, UNDER_REVIEW, RESOLVED

def complaint_reference():
    return 'FC-' + uuid.uuid4().hex.upper()

class Review(models.Model):
    booking = models.OneToOneField('bookings.Booking', on_delete=models.PROTECT, related_name='review')
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(max_length=3000, blank=True)
    status = models.CharField(max_length=20, choices=REVIEW_STATES, default=PENDING)
    is_featured = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    moderated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='moderated_reviews')
    moderated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-id']
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name='feedback_rating_range'),
            models.CheckConstraint(condition=models.Q(status__in=[s for s, _ in REVIEW_STATES]), name='feedback_review_state'),
            models.CheckConstraint(condition=models.Q(is_featured=False) | models.Q(status=PUBLISHED), name='feedback_featured_published'),
            models.CheckConstraint(condition=models.Q(version__gte=1), name='feedback_review_version'),
        ]

class Complaint(models.Model):
    reference = models.CharField(max_length=35, unique=True, default=complaint_reference, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='complaints')
    booking = models.ForeignKey('bookings.Booking', on_delete=models.PROTECT, null=True, blank=True, related_name='complaints')
    service = models.ForeignKey('catalog.Service', on_delete=models.PROTECT, related_name='complaints')
    description = models.TextField(max_length=5000)
    status = models.CharField(max_length=20, choices=COMPLAINT_STATES, default=UNDER_REVIEW)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=[s for s, _ in COMPLAINT_STATES]), name='feedback_complaint_state'),
            models.CheckConstraint(condition=models.Q(archived_at__isnull=True) | models.Q(status=RESOLVED), name='feedback_archive_resolved'),
        ]
        indexes = [models.Index(fields=['customer', '-created_at'], name='feedback_customer_created_idx'), models.Index(fields=['status', '-created_at'], name='feedback_status_created_idx')]

class ComplaintAttachment(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name='attachments')
    image = models.ImageField(upload_to='complaint_private/')
    created_at = models.DateTimeField(auto_now_add=True)

class ComplaintResponse(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name='responses')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='complaint_responses')
    is_staff = models.BooleanField()
    text = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['created_at', 'id']

class ComplaintHistory(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name='history')
    previous_status = models.CharField(max_length=20, choices=COMPLAINT_STATES, blank=True)
    new_status = models.CharField(max_length=20, choices=COMPLAINT_STATES)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['created_at', 'id']

class ComplaintEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    complaint = models.ForeignKey(Complaint, on_delete=models.PROTECT, related_name='events')
    kind = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["created_at", "id"], condition=models.Q(processed_at__isnull=True), name="complaint_event_pending_idx")]
