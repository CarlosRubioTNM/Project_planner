from django.contrib import admin

from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "department",
        "scope",
        "status",
        "owner",
        "start_date",
        "due_date",
        "created_at",
    )
    list_filter = ("department", "scope", "status", "due_date", "created_at")
    search_fields = (
        "title",
        "description",
        "owner__username",
        "owner__email",
        "department__name",
        "department__code",
    )
    filter_horizontal = ("members",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at")