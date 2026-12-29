from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _

from .models import CustomUser, Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name", "code", "description")
    ordering = ("name",)

@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "birth_date",
        "role",
        "get_departments",
        "is_active",
        "is_staff",
    )
    list_filter = ("role", "departments", "is_active", "is_staff", "is_superuser")
    search_fields = ("username", "email", "first_name", "last_name")
    filter_horizontal = ("departments", "groups", "user_permissions")
    ordering = ("username",)

    fieldsets = UserAdmin.fieldsets + (
        (
            _("Department & Role"),
            {"fields": ("role", "departments", "employee_or_student_id")},
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            _("Department & Role"),
            {
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "role",
                    "departments",
                    "employee_or_student_id",
                )
            },
        ),
    )

    @admin.display(description=_("Departments"))
    def get_departments(self, obj):
        return ", ".join(d.code for d in obj.departments.all())