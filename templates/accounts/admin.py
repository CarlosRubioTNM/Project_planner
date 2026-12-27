from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "is_active",
        "is_staff",
    )
    list_filter = ("role", "is_active", "is_staff", "is_superuser")
    search_fields = ("username", "email", "first_name", "last_name", "department")
    ordering = ("username",)

    fieldsets = UserAdmin.fieldsets + (
        (
            _("Department & Role"),
            {"fields": ("role", "department", "employee_or_student_id")},
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            _("Department & Role"),
            {"fields": ("email", "first_name", "last_name", "role", "department", "employee_or_student_id")},
        ),
    )