from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.projects.models import Project


class Task(models.Model):
    """
    Represents an actionable unit of work belonging to a Project.
    Supports assignment, priority levels, status tracking, and due dates.
    """

    class Status(models.TextChoices):
        TODO = "TODO", _("To Do")
        IN_PROGRESS = "IN_PROGRESS", _("In Progress")
        REVIEW = "REVIEW", _("In Review")
        DONE = "DONE", _("Done")

    class Priority(models.TextChoices):
        LOW = "LOW", _("Low")
        MEDIUM = "MEDIUM", _("Medium")
        HIGH = "HIGH", _("High")
        URGENT = "URGENT", _("Urgent")

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name=_("project"),
        help_text=_("The project this task belongs to."),
    )
    title = models.CharField(
        _("title"),
        max_length=200,
        help_text=_("Short, actionable summary of the task."),
    )
    description = models.TextField(
        _("description"),
        blank=True,
        help_text=_("Detailed instructions, acceptance criteria, or notes."),
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=Status.choices,
        default=Status.TODO,
        db_index=True,
    )
    priority = models.CharField(
        _("priority"),
        max_length=20,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tasks",
        verbose_name=_("assigned to"),
        help_text=_("User responsible for completing this task."),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_tasks",
        verbose_name=_("created by"),
        help_text=_("User who created this task."),
    )

    due_date = models.DateField(
        _("due date"),
        null=True,
        blank=True,
    )
    completed_at = models.DateTimeField(
        _("completed at"),
        null=True,
        blank=True,
        editable=False,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Task")
        verbose_name_plural = _("Tasks")
        ordering = ["due_date", "-priority", "-created_at"]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["assigned_to", "status"]),
            models.Index(fields=["due_date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} [{self.get_status_display()}]"

    def clean(self) -> None:
        super().clean()

        # Prevent assigning a due date that falls after the parent project's due date
        if (
            self.due_date
            and self.project_id
            and self.project.due_date
            and self.due_date > self.project.due_date
        ):
            raise ValidationError(
                {
                    "due_date": _(
                        "Task due date cannot be later than the project due date (%(date)s)."
                    )
                    % {"date": self.project.due_date}
                }
            )

    def save(self, *args, **kwargs) -> None:
        # Automatically stamp or clear completed_at based on task status
        if self.status == self.Status.DONE and self.completed_at is None:
            self.completed_at = timezone.now()
        elif self.status != self.Status.DONE and self.completed_at is not None:
            self.completed_at = None

        self.full_clean()
        super().save(*args, **kwargs)

    # --- Helper Properties ---
    @property
    def is_overdue(self) -> bool:
        if not self.due_date or self.status == self.Status.DONE:
            return False
        return self.due_date < timezone.localdate()

    def can_user_edit(self, user) -> bool:
        """
        Users can edit a task if they can manage the parent project
        or if they are the assigned contributor.
        """
        if not user or not user.is_authenticated:
            return False
        return self.project.can_user_manage(user) or self.assigned_to_id == user.pk

    def can_user_delete(self, user) -> bool:
        """
        Only users who can manage the parent project (or the task creator)
        can delete a task.
        """
        if not user or not user.is_authenticated:
            return False
        return self.project.can_user_manage(user) or self.created_by_id == user.pk