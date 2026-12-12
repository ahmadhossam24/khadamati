from django.apps import apps as global_apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission

ROLE_PERMISSIONS = {
    "Customer": "access_customer_portal",
    "Technician": "access_technician_portal",
    "Support": "access_support_portal",
    "Manager": "access_manager_portal",
}

def ensure_roles(sender, using="default", **kwargs):
    # Called after migrations, including test database flushes. Preserve future app permissions.
    create_permissions(sender, verbosity=0, using=using, apps=kwargs.get("apps") or global_apps)
    for role, codename in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.using(using).get_or_create(name=role)
        perm = Permission.objects.using(using).get(content_type__app_label="accounts", content_type__model="user", codename=codename)
        group.permissions.add(perm)

def assign_role(user, role):
    if role not in ROLE_PERMISSIONS:
        raise ValueError("Unknown role")
    user.groups.remove(*Group.objects.filter(name__in=ROLE_PERMISSIONS))
    user.groups.add(Group.objects.get(name=role))
    user.is_staff = role != "Customer" or user.is_superuser
    user.save(update_fields=["is_staff"])
