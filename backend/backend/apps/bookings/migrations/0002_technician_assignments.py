from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('bookings', '0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='TechnicianAssignment', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('assigned_at', models.DateTimeField(auto_now_add=True)),
            ('unassigned_at', models.DateTimeField(blank=True, null=True)),
            ('end_reason', models.CharField(blank=True, max_length=500)),
            ('booking', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='assignments', to='bookings.booking')),
            ('technician', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='technician_assignments', to=settings.AUTH_USER_MODEL)),
            ('assigned_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='assignments_created', to=settings.AUTH_USER_MODEL)),
            ('unassigned_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='assignments_ended', to=settings.AUTH_USER_MODEL)),
        ], options={'ordering':['assigned_at','id'], 'indexes':[models.Index(fields=['technician','unassigned_at'], name='assignment_tech_active_idx')], 'constraints':[
            models.UniqueConstraint(fields=['booking','technician'], condition=models.Q(unassigned_at__isnull=True), name='unique_active_tech_assignment'),
            models.CheckConstraint(condition=(models.Q(unassigned_at__isnull=True, unassigned_by__isnull=True) | models.Q(unassigned_at__isnull=False, unassigned_by__isnull=False)), name='assignment_end_consistent'),
            models.CheckConstraint(condition=(models.Q(unassigned_at__isnull=True) | models.Q(unassigned_at__gte=models.F('assigned_at'))), name='assignment_end_after_start'),
        ]}),
        migrations.CreateModel(name='CompletionTechnician', fields=[
            ('id',models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('captured_at',models.DateTimeField()),
            ('booking',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='completion_technicians', to='bookings.booking')),
            ('technician',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='completed_bookings', to=settings.AUTH_USER_MODEL)),
        ], options={'ordering':['id'],'constraints':[models.UniqueConstraint(fields=['booking','technician'],name='unique_booking_completion_tech')]}),
    ]
