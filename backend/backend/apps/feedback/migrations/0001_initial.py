import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import apps.feedback.models

REVIEW_STATES = [('pending','Pending moderation'),('published','Published'),('hidden','Hidden')]
COMPLAINT_STATES = [('under_review','Under Review'),('in_progress','In Progress'),('resolved','Resolved')]
PROTECT = django.db.models.deletion.PROTECT

def pk():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')

class Migration(migrations.Migration):
    initial = True
    dependencies = [('bookings','0002_technician_assignments'), ('catalog','0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='Review',fields=[
            ('id',pk()),('rating',models.PositiveSmallIntegerField()),
            ('comment',models.TextField(blank=True,max_length=3000)),
            ('status',models.CharField(choices=REVIEW_STATES,default='pending',max_length=20)),
            ('is_featured',models.BooleanField(default=False)),
            ('version',models.PositiveIntegerField(default=1)),
            ('moderated_at',models.DateTimeField(blank=True,null=True)),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('booking',models.OneToOneField(on_delete=PROTECT,related_name='review',to='bookings.booking')),
            ('moderated_by',models.ForeignKey(blank=True,null=True,on_delete=PROTECT,related_name='moderated_reviews',to=settings.AUTH_USER_MODEL)),
        ],options={'ordering':['-updated_at','-id'],'constraints':[
            models.CheckConstraint(condition=models.Q(rating__gte=1,rating__lte=5),name='feedback_rating_range'),
            models.CheckConstraint(condition=models.Q(status__in=['pending','published','hidden']),name='feedback_review_state'),
            models.CheckConstraint(condition=models.Q(is_featured=False)|models.Q(status='published'),name='feedback_featured_published'),
            models.CheckConstraint(condition=models.Q(version__gte=1),name='feedback_review_version'),
        ]}),
        migrations.CreateModel(name='Complaint',fields=[
            ('id',pk()),('reference',models.CharField(default=apps.feedback.models.complaint_reference,editable=False,max_length=35,unique=True)),
            ('description',models.TextField(max_length=5000)),
            ('status',models.CharField(choices=COMPLAINT_STATES,default='under_review',max_length=20)),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('archived_at',models.DateTimeField(blank=True,null=True)),
            ('booking',models.ForeignKey(blank=True,null=True,on_delete=PROTECT,related_name='complaints',to='bookings.booking')),
            ('customer',models.ForeignKey(on_delete=PROTECT,related_name='complaints',to=settings.AUTH_USER_MODEL)),
            ('service',models.ForeignKey(on_delete=PROTECT,related_name='complaints',to='catalog.service')),
        ],options={'ordering':['-created_at','-id'],'constraints':[
            models.CheckConstraint(condition=models.Q(status__in=['under_review','in_progress','resolved']),name='feedback_complaint_state'),
            models.CheckConstraint(condition=models.Q(archived_at__isnull=True)|models.Q(status='resolved'),name='feedback_archive_resolved'),
        ],'indexes':[models.Index(fields=['customer','-created_at'],name='feedback_customer_created_idx'),models.Index(fields=['status','-created_at'],name='feedback_status_created_idx')]}),
        migrations.CreateModel(name='ComplaintAttachment',fields=[
            ('id',pk()),('image',models.ImageField(upload_to='complaint_private/')),('created_at',models.DateTimeField(auto_now_add=True)),
            ('complaint',models.ForeignKey(on_delete=PROTECT,related_name='attachments',to='feedback.complaint')),
        ]),
        migrations.CreateModel(name='ComplaintResponse',fields=[
            ('id',pk()),('is_staff',models.BooleanField()),('text',models.TextField(max_length=5000)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('author',models.ForeignKey(on_delete=PROTECT,related_name='complaint_responses',to=settings.AUTH_USER_MODEL)),
            ('complaint',models.ForeignKey(on_delete=PROTECT,related_name='responses',to='feedback.complaint')),
        ],options={'ordering':['created_at','id']}),
        migrations.CreateModel(name='ComplaintHistory',fields=[
            ('id',pk()),('previous_status',models.CharField(blank=True,choices=COMPLAINT_STATES,max_length=20)),
            ('new_status',models.CharField(choices=COMPLAINT_STATES,max_length=20)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('changed_by',models.ForeignKey(on_delete=PROTECT,to=settings.AUTH_USER_MODEL)),
            ('complaint',models.ForeignKey(on_delete=PROTECT,related_name='history',to='feedback.complaint')),
        ],options={'ordering':['created_at','id']}),
        migrations.CreateModel(name='ComplaintEvent',fields=[
            ('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
            ('kind',models.CharField(max_length=40)),('payload',models.JSONField(default=dict)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('processed_at',models.DateTimeField(blank=True,null=True)),
            ('complaint',models.ForeignKey(on_delete=PROTECT,related_name='events',to='feedback.complaint')),
        ]),
    ]
