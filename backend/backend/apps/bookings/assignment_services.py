from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from apps.accounts.models import User
from .models import Booking, TechnicianAssignment, CompletionTechnician
from .services import WorkflowError, record_event
from .workflow import can_add_assignment

def technician_accounts():
    # An active staff member explicitly in the Technician role, not a manager
    # merely inheriting a permission via superuser status.
    return User.objects.filter(is_active=True, is_staff=True, is_superuser=False, groups__name='Technician')

def is_technician(user):
    return bool(user.is_authenticated and user.is_active and user.is_staff and not user.is_superuser
                and user.groups.filter(name='Technician').exists()
                and user.has_perm('accounts.access_technician_portal'))

def require_manager(actor):
    if not (actor.is_authenticated and actor.is_active and actor.has_perm('accounts.access_manager_portal')):
        raise PermissionDenied

def _target(technician_id):
    technician = technician_accounts().filter(pk=technician_id).first()
    if technician is None:
        raise WorkflowError('Choose an active technician account.')
    return technician

def _active(booking, assignment_id):
    return TechnicianAssignment.objects.get(pk=assignment_id, booking=booking, unassigned_at__isnull=True)

def _add(booking, actor, technician):
    if not can_add_assignment(booking.status):
        raise WorkflowError('New assignments are allowed only for Under Review or Processing bookings.')
    if booking.assignments.filter(technician=technician, unassigned_at__isnull=True).exists():
        raise WorkflowError('This technician is already assigned.')
    assignment = TechnicianAssignment.objects.create(booking=booking, technician=technician, assigned_by=actor)
    record_event(booking, 'booking.technician_assigned', technician_id=technician.pk, assignment_id=assignment.pk)
    return assignment

def _end(assignment, actor, reason):
    assignment.unassigned_at = timezone.now()
    assignment.unassigned_by = actor
    assignment.end_reason = reason
    assignment.save(update_fields=['unassigned_at','unassigned_by','end_reason'])
    record_event(assignment.booking, 'booking.technician_unassigned', technician_id=assignment.technician_id, assignment_id=assignment.pk)

@transaction.atomic
def add_assignment(booking_id, actor, technician_id):
    require_manager(actor)
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    return _add(booking, actor, _target(technician_id))

@transaction.atomic
def remove_assignment(booking_id, assignment_id, actor, reason=''):
    require_manager(actor)
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    assignment = _active(booking, assignment_id)
    _end(assignment, actor, reason)
    return assignment

@transaction.atomic
def replace_assignment(booking_id, assignment_id, actor, technician_id, reason=''):
    require_manager(actor)
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    original = _active(booking, assignment_id)
    # Validate and add before ending the old assignment. Any failure rolls back both.
    replacement = _add(booking, actor, _target(technician_id))
    _end(original, actor, reason or 'Replaced by another technician')
    return replacement

def capture_completion_team(booking, captured_at):
    # Caller already holds Booking row lock; all assignment mutations take it too.
    current = booking.assignments.filter(unassigned_at__isnull=True).values_list('technician_id', flat=True)
    CompletionTechnician.objects.bulk_create([
        CompletionTechnician(booking=booking, technician_id=pk, captured_at=captured_at)
        for pk in current
    ])

def release_canceled_team(booking, actor):
    # Called within the same locked transaction as the cancellation.
    for assignment in booking.assignments.filter(unassigned_at__isnull=True):
        _end(assignment, actor, 'Booking canceled')
