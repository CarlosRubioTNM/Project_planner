from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import Department

class Project(models.Model):
    """
    Represents an academic or administrative project within the department.
    Can be scoped either as an INDIVIDUAL project (user-owned) or a
    DEPARTMENT project (created and managed exclusively by the Head of Department).
    """

    class Scope(models.TextChoices):
        INDIVIDUAL = "INDIVIDUAL", _("Individual")
        DEPARTMENT = "DEPARTMENT", _("Department")

    class Status(models.TextChoices):
        PLANNING = "PLANNING", _("Planning")
        ACTIVE = "ACTIVE", _("Active")
        ON_HOLD = "ON_HOLD", _("On Hold")
        COMPLETED = "COMPLETED", _("Completed")
        ARCHIVED = "ARCHIVED", _("Archived")

    title = models.CharField(
        _("title"),
        max_length=200,
        help_text=_("Clear, descriptive name for the project."),
    )
    description = models.TextField(
        _("description"),
        blank=True,
        help_text=_("Goals, scope, deliverables, or academic context."),
    )
    scope = models.CharField(
        _("scope"),
        max_length=20,
        choices=Scope.choices,
        default=Scope.INDIVIDUAL,
        db_index=True,
        help_text=_(
            "Department-wide projects can only be created and managed by the Head of Department."
        ),
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNING,
        db_index=True,
    )

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_projects",
        verbose_name=_("owner"),
        help_text=_("User who created and owns this project."),
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="member_projects",
        blank=True,
        verbose_name=_("members"),
        help_text=_("Users assigned to collaborate on or view this project."),
    )

    start_date = models.DateField(
        _("start date"),
        null=True,
        blank=True,
    )
    due_date = models.DateField(
        _("due date"),
        null=True,
        blank=True,
    )
    
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,  # Prevents accidentally deleting a dept with projects
        related_name="projects",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Project")
        verbose_name_plural = _("Projects")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["scope", "status"]),
            models.Index(fields=["owner", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_scope_display()})"

    def clean(self) -> None:
        super().clean()

        # 1. Enforce date consistency
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValidationError(
                {"due_date": _("Due date cannot be earlier than the start date.")}
            )

        # 2. Enforce MVP business rule: Only Head of Department can create/own department projects
        if (
            self.scope == self.Scope.DEPARTMENT
            and self.owner_id
            and not (
                self.owner.is_head_of_department
                or self.owner.is_sub_director
                or self.owner.is_admin_role
            )
        ):
            raise ValidationError(
                {
                    "scope": (
                        "Only the Head of Department, Sub-Director, or Admin is permitted "
                        "to create and manage department-wide projects."
                    )
                }
            )

    def save(self, *args, **kwargs) -> None:
        # Ensure clean() validation runs on programmatic saves as well as forms
        self.full_clean()
        super().save(*args, **kwargs)

    # --- Helper Properties ---
    @property
    def is_department_project(self) -> bool:
        return self.scope == self.Scope.DEPARTMENT

    @property
    def is_individual_project(self) -> bool:
        return self.scope == self.Scope.INDIVIDUAL

    @property
    def is_overdue(self) -> bool:
        if not self.due_date or self.status in {
            self.Status.COMPLETED,
            self.Status.ARCHIVED,
        }:
            return False
        return self.due_date < timezone.localdate()

    def can_user_manage(self, user) -> bool:
        """
        Determines whether a given user can edit/delete this project.
        - Department projects: strictly Head of Department.
        - Individual projects: the project owner (or Admin role).
        """
        if not user or not user.is_authenticated:
            return False
        if self.is_department_project:
            return user.can_manage_department_projects
        return self.owner_id == user.pk or user.is_admin_role

    def can_user_view(self, user) -> bool:
        """
        Determines whether a given user can view this project.
        - Department projects: visible to all authenticated users in the department.
        - Individual projects: visible to the owner, assigned members,
          Head of Department, or Admin.
        """
        if not user or not user.is_authenticated:
            return False
        if self.is_department_project:
            return True
        return (
            self.owner_id == user.pk
            or user.is_head_of_department
            or user.is_admin_role
            or self.members.filter(pk=user.pk).exists()
        )