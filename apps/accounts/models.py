from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=20, unique=True)  # e.g., "CS", "MATH"
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

class CustomUser(AbstractUser):
    """
    Custom user model for the university department project planner.
    Includes role-based access control (RBAC) supporting the MVP roles.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", _("Admin")
        SUB_DIRECTOR = "SUB_DIRECTOR", _("Sub-Director")
        HEAD_OF_DEPARTMENT = "HEAD_OF_DEPT", _("Head of Department")
        TEACHER = "TEACHER", _("Teacher")
        CONTRIBUTOR = "CONTRIBUTOR", _("Contributor")
        VIEWER = "VIEWER", _("Viewer")
        SUPERVISOR = "SUPERVISOR", _("Supervisor")

    # Enforce unique email addresses for reliable identification & login flows
    email = models.EmailField(_("email address"), unique=True)

    role = models.CharField(
        _("role"),
        max_length=20,
        choices=Role.choices,
        default=Role.VIEWER,
        db_index=True,
        help_text=_("Defines the user's permission level within the department."),
    )

    departments = models.ManyToManyField(
        Department,
        related_name="users",
        blank=False,  # Enforced in forms/admin
    )

    employee_or_student_id = models.CharField(
        _("institutional ID"),
        max_length=50,
        blank=True,
        null=True,
        unique=True,
        help_text=_("Optional university staff or student ID."),
    )
    
    birth_date = models.DateField(
        null=True,
        blank=True,
        help_text="Used to display department birthday announcements on the TV calendar (year is hidden).",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("User")
        verbose_name_plural = _("Users")
        ordering = ["last_name", "first_name", "username"]

    def __str__(self) -> str:
        full_name = self.get_full_name()
        display_name = full_name if full_name else self.username
        return f"{display_name} ({self.get_role_display()})"

    # --- Role helper properties ---
    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_head_of_department(self) -> bool:
        return self.role == self.Role.HEAD_OF_DEPARTMENT

    @property
    def is_teacher(self) -> bool:
        return self.role == self.Role.TEACHER

    @property
    def is_contributor(self) -> bool:
        return self.role == self.Role.CONTRIBUTOR

    @property
    def is_viewer(self) -> bool:
        return self.role == self.Role.VIEWER

    @property
    def is_supervisor(self) -> bool:
        return self.role == self.Role.SUPERVISOR

    # --- Business logic permission helpers ---
    @property
    def can_manage_department_projects(self) -> bool:
        """
        Only the Head of Department is allowed to create and manage
        department-wide projects per MVP requirements.
        """
        return self.is_head_of_department

    @property
    def can_create_individual_projects(self) -> bool:
        """
        All roles except Viewer can create personal projects.
        Adjust if your department policy restricts this further.
        """
        return self.role in {
            self.Role.ADMIN,
            self.Role.HEAD_OF_DEPARTMENT,
            self.Role.TEACHER,
            self.Role.CONTRIBUTOR,
            self.Role.SUPERVISOR,
        }
    
    @property
    def is_sub_director(self) -> bool:
        return self.role == self.Role.SUB_DIRECTOR
        
