from django.contrib import admin

from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "project",
        "status",
        "priority",
        "assigned_to",
        "due_date",
        "completed_at",
    )
    list_filter = ("status", "priority", "due_date", "project__scope")
    search_fields = (
        "title",
        "description",
        "project__title",
        "assigned_to__username",
        "assigned_to__email",
    )
    autocomplete_fields = ("project", "assigned_to", "created_by")
    date_hierarchy = "due_date"
    readonly_fields = ("completed_at", "created_at", "updated_at")