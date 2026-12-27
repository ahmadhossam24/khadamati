from django.conf import settings
from django.db import models
from django.utils import timezone

TARGETS = [
    ('customer_support','Customer support'), ('staff_support','Staff support'),
    ('customer_booking','Customer booking'), ('staff_booking','Manager booking'),
    ('technician_booking','Technician booking'), ('customer_complaint','Customer complaint'),
    ('staff_complaint','Manager complaint'),
    ('staff_ad_request','Manager advertisement request'), ('public_advertisement','Public advertisement'),
    ('staff_application','Manager technician application'),
]

class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='notifications')
    # Source + UUID namespaced so future advertisement/chat events can reuse this delivery table.
    event_source = models.CharField(max_length=40)
    event_id = models.UUIDField()
    kind = models.CharField(max_length=60)
    target_type = models.CharField(max_length=30, choices=TARGETS)
    target_id = models.PositiveBigIntegerField()
    title = models.CharField(max_length=150)
    message = models.CharField(max_length=500)
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-occurred_at','-id']
        constraints = [
            models.UniqueConstraint(fields=['recipient','event_source','event_id'],name='notification_recipient_event_unique'),
            models.CheckConstraint(condition=models.Q(target_id__gt=0),name='notification_positive_target'),
            models.CheckConstraint(condition=models.Q(target_type__in=[t for t,_ in TARGETS]),name='notification_known_target'),
        ]
        indexes = [
            models.Index(fields=['recipient','-occurred_at','-id'],name='notification_inbox_idx'),
            models.Index(fields=['recipient'],condition=models.Q(read_at__isnull=True),name='notification_unread_idx'),
        ]
