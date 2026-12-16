import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import apps.bookings.models

STATUS = [('under_review','Under Review'),('processing','Processing'),('finished','Finished'),('canceled','Canceled')]

def pk(): return models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')

class Migration(migrations.Migration):
    initial = True
    dependencies = [('catalog','0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='Booking',fields=[
            ('id',pk()),('reference',models.CharField(default=apps.bookings.models.new_reference,editable=False,max_length=35,unique=True)),
            ('customer_name',models.CharField(max_length=160)),('contact_phone',models.CharField(max_length=16)),('contact_email',models.EmailField(blank=True,max_length=254)),
            ('address',models.CharField(max_length=1000)),('description',models.TextField(max_length=5000)),('status',models.CharField(choices=STATUS,default='under_review',max_length=20)),
            ('preferred_date',models.DateField(blank=True,null=True)),('scheduled_at',models.DateTimeField(blank=True,null=True)),('completed_at',models.DateTimeField(blank=True,null=True)),('canceled_at',models.DateTimeField(blank=True,null=True)),('cancellation_reason',models.CharField(blank=True,max_length=1000)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
            ('customer',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='bookings',to=settings.AUTH_USER_MODEL)),
            ('service',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='bookings',to='catalog.service')),
        ],options={'ordering':['-created_at','-id'],'indexes':[models.Index(fields=['customer','-created_at'],name='booking_customer_created_idx'),models.Index(fields=['status','-created_at'],name='booking_status_created_idx')], 'constraints':[
            models.CheckConstraint(condition=models.Q(status__in=[s for s,_ in STATUS]),name='booking_valid_status'),
            models.CheckConstraint(condition=(models.Q(status='finished',completed_at__isnull=False)|(~models.Q(status='finished')&models.Q(completed_at__isnull=True))),name='booking_completed_consistent'),
            models.CheckConstraint(condition=(models.Q(status='canceled',canceled_at__isnull=False)|(~models.Q(status='canceled')&models.Q(canceled_at__isnull=True))),name='booking_canceled_consistent'),
            models.CheckConstraint(condition=models.Q(contact_phone__regex=r'^[+][1-9][0-9]{1,14}$'),name='booking_phone_shape'),
        ]}),
        migrations.CreateModel(name='BookingAttachment',fields=[('id',pk()),('image',models.ImageField(upload_to='booking_private/')),('created_at',models.DateTimeField(auto_now_add=True)),('booking',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='attachments',to='bookings.booking'))]),
        migrations.CreateModel(name='BookingStatusHistory',fields=[('id',pk()),('previous_status',models.CharField(blank=True,choices=STATUS,max_length=20)),('new_status',models.CharField(choices=STATUS,max_length=20)),('reason',models.CharField(blank=True,max_length=1000)),('created_at',models.DateTimeField(auto_now_add=True)),('booking',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='history',to='bookings.booking')),('changed_by',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL))],options={'ordering':['created_at','id']}),
        migrations.CreateModel(name='BookingEvent',fields=[('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),('kind',models.CharField(max_length=40)),('payload',models.JSONField(default=dict)),('created_at',models.DateTimeField(auto_now_add=True)),('processed_at',models.DateTimeField(blank=True,null=True)),('booking',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='events',to='bookings.booking'))]),
    ]
