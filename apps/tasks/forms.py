from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.projects.models import Project

from .models import Task

User = get_user_model()


class TaskForm(forms.ModelForm):
    """
    Form for creating and editing tasks within a project.
    Accepts optional `project` and `user` kwargs to dynamically filter
    eligible assignees and validate due dates against the parent project.
    """

    class Meta:
        model = Task
        fields = (
            "title",
            "description",
            "status",
            "priority",
            "assigned_to",
            "due_date",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        self.project: Project | None = kwargs.pop("project", None)
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        # Resolve the parent project when editing an existing task
        if not self.project and self.instance and self.instance.project_id:
            self.project = self.instance.project

        # Scope the assignee dropdown to relevant users
        if self.project:
            if self.project.is_department_project:
                self.fields["assigned_to"].queryset = User.objects.filter(
                    is_active=True
                ).order_by("last_name", "first_name", "username")
            else:
                self.fields["assigned_to"].queryset = (
                    User.objects.filter(
                        Q(pk=self.project.owner_id)
                        | Q(pk__in=self.project.members.values_list("pk", flat=True))
                    )
                    .distinct()
                    .order_by("last_name", "first_name", "username")
                )

            if self.project.due_date:
                self.fields["due_date"].help_text = _(
                    "Must be on or before the project due date (%(date)s)."
                ) % {"date": self.project.due_date}

    def clean_due_date(self):
        due_date = self.cleaned_data.get("due_date")
        if (
            due_date
            and self.project
            and self.project.due_date
            and due_date > self.project.due_date
        ):
            raise forms.ValidationError(
                _(
                    "Task due date cannot be later than the project due date (%(date)s)."
                )
                % {"date": self.project.due_date}
            )
        return due_date


class TaskStatusUpdateForm(forms.ModelForm):
    """
    Minimal form allowing assigned contributors to update only a task's status
    (ideal for dashboard quick actions or HTMX inline updates).
    """

    class Meta:
        model = Task
        fields = ("status",)