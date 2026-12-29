from django.contrib import admin
from .models import DepartmentEvent


@admin.register(DepartmentEvent)
class DepartmentEventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "event_type",
        "department",
        "date",
        "start_time",
        "location",
        "is_recurring_yearly",
        "created_by",
    )
    list_filter = (
        "event_type",
        "department",
        "is_recurring_yearly",
        "date",
    )
    search_fields = (
        "title",
        "location",
        "description",
    )
    date_hierarchy = "date"
    ordering = ("date", "start_time", "title")
    readonly_fields = ("created_by", "created_at")

    fieldsets = (
        (
            "Event Details",
            {
                "fields": (
                    "title",
                    "event_type",
                    "department",
                    "location",
                    "description",
                )
            },
        ),
        (
            "Schedule",
            {
                "fields": (
                    "date",
                    "start_time",
                    "is_recurring_yearly",
                )
            },
        ),
        (
            "Metadata",
            {
                "fields": ("created_by", "created_at"),
                "classes": ("collapse",),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        if not obj.pk and not obj.created_by:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)