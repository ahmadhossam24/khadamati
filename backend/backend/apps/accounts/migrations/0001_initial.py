# Initial schema; authored manually because Django is unavailable in the build environment.
import uuid
import django.utils.timezone
import apps.accounts.models
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [("auth", "0012_alter_user_first_name_max_length")]
    operations = [
        migrations.CreateModel(
            name="User",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("password", models.CharField(max_length=128, verbose_name="password")),
                ("last_login", models.DateTimeField(blank=True, null=True, verbose_name="last login")),
                ("is_superuser", models.BooleanField(default=False, help_text="Designates that this user has all permissions without explicitly assigning them.", verbose_name="superuser status")),
                ("first_name", models.CharField(blank=True, max_length=150, verbose_name="first name")),
                ("last_name", models.CharField(blank=True, max_length=150, verbose_name="last name")),
                ("email", models.EmailField(blank=True, max_length=254, verbose_name="email address")),
                ("is_staff", models.BooleanField(default=False, help_text="Designates whether the user can log into this admin site.", verbose_name="staff status")),
                ("is_active", models.BooleanField(default=True, help_text="Designates whether this user should be treated as active. Unselect this instead of deleting accounts.", verbose_name="active")),
                ("date_joined", models.DateTimeField(default=django.utils.timezone.now, verbose_name="date joined")),
                ("phone_number", models.CharField(max_length=16, unique=True)),
                ("default_address", models.TextField(blank=True)),
                ("phone_verified_at", models.DateTimeField(blank=True, null=True)),
                ("groups", models.ManyToManyField(blank=True, help_text="The groups this user belongs to. A user will get all permissions granted to each of their groups.", related_name="user_set", related_query_name="user", to="auth.group", verbose_name="groups")),
                ("user_permissions", models.ManyToManyField(blank=True, help_text="Specific permissions for this user.", related_name="user_set", related_query_name="user", to="auth.permission", verbose_name="user permissions")),
            ],
            options={"verbose_name":"user","verbose_name_plural":"users","abstract":False,"permissions":[("access_customer_portal","Can access customer portal"),("access_technician_portal","Can access technician portal"),("access_support_portal","Can access support portal"),("access_manager_portal","Can access manager portal")]},
            managers=[("objects",apps.accounts.models.UserManager())],
        ),
        migrations.AddConstraint(model_name="user", constraint=models.CheckConstraint(condition=models.Q(phone_number__regex=r"^[+][1-9][0-9]{1,14}$"), name="accounts_user_e164_shape")),
        migrations.CreateModel(name="OTPChallenge", fields=[
            ("id",models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("phone_number",models.CharField(db_index=True,max_length=16)),
            ("code_digest",models.CharField(max_length=64)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("expires_at",models.DateTimeField()),
            ("attempt_count",models.PositiveSmallIntegerField(default=0)),
            ("consumed_at",models.DateTimeField(blank=True,null=True)),
            ("invalidated_at",models.DateTimeField(blank=True,null=True)),
            ("delivered_at",models.DateTimeField(blank=True,null=True)),
        ], options={"indexes":[models.Index(fields=["phone_number","-created_at"],name="otp_phone_created_idx")]}),
        migrations.CreateModel(name="RateBucket", fields=[
            ("key",models.CharField(max_length=64, primary_key=True, serialize=False)),
            ("window_started_at",models.DateTimeField()),
            ("count",models.PositiveIntegerField(default=0)),
        ]),
    ]
