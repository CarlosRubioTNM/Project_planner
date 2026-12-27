from django import forms
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import Department
from .models import Project


class ProjectForm(forms.ModelForm):
    """
    Project creation/update form with role-based scope and department restrictions:
    - ADMIN & SUB_DIRECTOR: Can select any active department and any scope.
    - HEAD_OF_DEPARTMENT: Can select any of their own departments and any scope.
    - Other roles (Teacher, Contributor, Supervisor): Restricted to their own
      departments and INDIVIDUAL project scope.
    """

    class Meta:
        model = Project
        fields = (
            "title",
            "description",
            "department",
            "scope",
            "status",
            "members",
            "start_date",
            "due_date",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "members": forms.SelectMultiple(attrs={"size": 6}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

        if user is None:
            return

        # 1. Department scoping
        if user.is_admin_role or user.is_sub_director:
            self.fields["department"].queryset = Department.objects.filter(
                is_active=True
            )
        else:
            user_depts = user.departments.filter(is_active=True)
            self.fields["department"].queryset = user_depts

            # Pre-select the department if the user only belongs to one
            if not self.instance.pk and user_depts.count() == 1:
                self.fields["department"].initial = user_depts.first()

        # 2. Scope scoping
        if not (
            user.is_admin_role
            or user.is_sub_director
            or user.is_head_of_department
        ):
            self.fields["scope"].choices = [
                (Project.Scope.INDIVIDUAL, _("Individual")),
            ]
            self.fields["scope"].initial = Project.Scope.INDIVIDUAL
            
    def clean_department(self):
        department = self.cleaned_data.get("department")
        if not department:
            raise forms.ValidationError(_("A project must belong to a department."))

        if (
            self.user
            and not (self.user.is_admin_role or self.user.is_sub_director)
            and not self.user.departments.filter(pk=department.pk).exists()
        ):
            raise forms.ValidationError(
                _("You cannot assign a project to a department you do not belong to.")
            )
        return department

    def clean_scope(self) -> str:
        scope = self.cleaned_data.get("scope")
        if (
            scope == Project.Scope.DEPARTMENT
            and self.user
            and not (
                self.user.is_admin_role
                or self.user.is_sub_director
                or self.user.is_head_of_department
            )
        ):
            raise forms.ValidationError(
                _("Only a Head of Department, Sub-Director, or Admin can create department-wide projects.")
            )
        return scope

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        due_date = cleaned_data.get("due_date")

        if start_date and due_date and due_date < start_date:
            self.add_error(
                "due_date",
                _("Due date cannot be earlier than the start date."),
            )
        return cleaned_data