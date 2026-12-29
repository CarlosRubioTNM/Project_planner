from django.db import models

from django.conf import settings
from django.db import models
from apps.accounts.models import Department


class DepartmentEvent(models.Model):
    class EventType(models.TextChoices):
        STUDENT_VISIT = "STUDENT_VISIT", "Student Visit"
        BIRTHDAY = "BIRTHDAY", "Birthday"
        GENERAL = "GENERAL", "Department Event"

    title = models.CharField(max_length=200)
    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices,
        default=EventType.STUDENT_VISIT,
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name="events",
    )
    date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    is_recurring_yearly = models.BooleanField(
        default=False,
        help_text="Check for annual events like birthdays or yearly ceremonies.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time", "title"]

    def __str__(self):
        return f"{self.title} ({self.get_event_type_display()} - {self.date})"