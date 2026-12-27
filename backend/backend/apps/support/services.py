from django.db.models import Q
from apps.accounts.models import User
from apps.bookings.views import customer, manager

def support(user):
    return user.is_authenticated and user.is_active and user.has_perm('accounts.access_support_portal')

def staff(user):
    return support(user) or manager(user)

def owner_role(user):
    return customer(user) and not user.is_staff and not staff(user)

def agents():
    # Managers have oversight; only active support-role accounts receive assignments.
    return User.objects.filter(is_active=True).filter(
        Q(user_permissions__content_type__app_label='accounts',user_permissions__codename='access_support_portal') |
        Q(groups__permissions__content_type__app_label='accounts',groups__permissions__codename='access_support_portal')
    ).distinct()

def name(user):
    return user.get_full_name() or user.phone_number
