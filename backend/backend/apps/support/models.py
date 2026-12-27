import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

STATUS = [('open','Open'),('pending','Pending'),('closed','Closed')]
SIDES = [('customer','Customer'),('staff','Staff')]
ACTIVE = ('open','pending')

class Conversation(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='support_conversations')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='assigned_conversations')
    status = models.CharField(max_length=10,choices=STATUS,default='open')
    last_message_sequence = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True,blank=True)
    class Meta:
        ordering = ['-updated_at','-id']
        constraints = [
            models.UniqueConstraint(fields=['customer'],condition=Q(status__in=ACTIVE),name='support_one_active_customer'),
            models.CheckConstraint(condition=Q(status__in=ACTIVE,closed_at__isnull=True)|Q(status='closed',closed_at__isnull=False),name='support_valid_lifecycle'),
        ]
        indexes = [models.Index(fields=['status','-updated_at'],name='support_inbox_idx')]

class ConversationBooking(models.Model):
    conversation = models.ForeignKey(Conversation,on_delete=models.PROTECT,related_name='booking_links')
    booking = models.ForeignKey('bookings.Booking',on_delete=models.PROTECT,related_name='support_links')
    created_at = models.DateTimeField(default=timezone.now)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['conversation','booking'],name='support_unique_booking_link')]

class Message(models.Model):
    conversation = models.ForeignKey(Conversation,on_delete=models.PROTECT,related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    sender_side = models.CharField(max_length=10,choices=SIDES)
    sequence = models.PositiveIntegerField()
    client_id = models.UUIDField(default=uuid.uuid4)
    text = models.TextField(max_length=4000)
    created_at = models.DateTimeField(default=timezone.now)
    class Meta:
        ordering = ['sequence']
        constraints = [
            models.UniqueConstraint(fields=['conversation','sequence'],name='support_unique_sequence'),
            models.UniqueConstraint(fields=['conversation','sender','client_id'],name='support_unique_client_msg'),
            models.CheckConstraint(condition=Q(sequence__gt=0,sender_side__in=['customer','staff']),name='support_valid_message'),
        ]

class ReadState(models.Model):
    conversation = models.ForeignKey(Conversation,on_delete=models.PROTECT,related_name='read_states')
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    side = models.CharField(max_length=10,choices=SIDES)
    last_read_sequence = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(default=timezone.now)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['conversation','user'],name='support_unique_reader'),
                       models.CheckConstraint(condition=Q(side__in=['customer','staff']),name='support_valid_reader')]

class SupportEvent(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    conversation = models.ForeignKey(Conversation,on_delete=models.PROTECT)
    kind = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True,blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True,blank=True)
    class Meta:
        indexes = [models.Index(fields=['created_at'],condition=Q(processed_at__isnull=True),name='support_event_ready_idx')]
