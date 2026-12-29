from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from apps.accounts.permissions import CanCreateIndividualProjectMixin
from apps.accounts.models import Department
from .forms import ProjectForm
from .models import Project

def get_visible_projects_for_user(user):
    """
    Centralized queryset helper enforcing multi-department isolation
    and role-based project visibility.
    """
    base_qs = Project.objects.select_related("owner", "department").prefetch_related("members")

    # 1. Admin & Sub-Director see everything across all departments
    if user.is_admin_role or user.is_sub_director:
        return base_qs

    user_departments = user.departments.all()

    # 2. Head of Department sees all projects in their department(s)
    if user.is_head_of_department:
        return base_qs.filter(department__in=user_departments).distinct()

    # 3. Teachers, Contributors, Supervisors, Viewers
    return (
        base_qs.filter(
            Q(scope=Project.Scope.DEPARTMENT, department__in=user_departments)
            | Q(owner=user)
            | Q(members=user)
        )
        .distinct()
    )

class ProjectManagePermissionMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Ensures the current user is allowed to edit or delete the target project:
    - Department projects: strictly Head of Department.
    - Individual projects: the owner or an Admin.
    """

    permission_denied_message = _(
        "You do not have permission to modify this project."
    )

    def test_func(self) -> bool:
        project: Project = self.get_object()
        return project.can_user_manage(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)


class ProjectListView(LoginRequiredMixin, ListView):
    """
    Lists all projects visible to the authenticated user:
    - All DEPARTMENT projects.
    - Individual projects where the user is the owner or a member.
    - Head of Department and Admin can view all projects.
    Supports optional GET filters: ?scope=DEPARTMENT|INDIVIDUAL and ?status=...
    """

    model = Project
    template_name = "projects/project_list.html"
    context_object_name = "projects"
    paginate_by = 15

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["projects/partials/project_table.html"]
        return [self.template_name]

    def get_queryset(self):
        user = self.request.user
        qs = get_visible_projects_for_user(user)

        # Optional filters
        scope = self.request.GET.get("scope")
        status = self.request.GET.get("status")
        department_id = self.request.GET.get("department")

        if scope:
            qs = qs.filter(scope=scope)
        if status:
            qs = qs.filter(status=status)

        # Only Admin & Sub-Director (or multi-dept users) can filter by department
        if department_id:
            qs = qs.filter(department_id=department_id)

        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.is_admin_role or user.is_sub_director:
            context["filter_departments"] = Department.objects.filter(is_active=True)
        else:
            context["filter_departments"] = user.departments.filter(is_active=True)
        return context


class ProjectDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """
    Displays full details for a single project, enforcing view permissions.
    """

    model = Project
    template_name = "projects/project_detail.html"
    context_object_name = "project"
    permission_denied_message = _(
        "You do not have permission to view this project."
    )

    def get_queryset(self):
        return get_visible_projects_for_user(self.request.user)

    def test_func(self) -> bool:
        project: Project = self.get_object()
        return project.can_user_view(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_manage"] = self.object.can_user_manage(self.request.user)
        return context


class ProjectCreateView(CanCreateIndividualProjectMixin, CreateView):
    """
    Creates a new project.
    - Passes `user` to ProjectForm so non-Head-of-Department users are
      restricted to INDIVIDUAL scope.
    - Assigns `owner = request.user` automatically before saving.
    """

    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.owner = self.request.user

        # Extra server-side guard in case of tampered POST payload
        if (
            form.instance.scope == Project.Scope.DEPARTMENT
            and not self.request.user.can_manage_department_projects
        ):
            raise PermissionDenied(
                _(
                    "Only the Head of Department can create department-wide projects."
                )
            )

        messages.success(
            self.request,
            _("Project '%(title)s' created successfully.")
            % {"title": form.instance.title},
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("projects:detail", kwargs={"pk": self.object.pk})


class ProjectUpdateView(ProjectManagePermissionMixin, UpdateView):
    """
    Updates an existing project if the user has management permissions.
    """

    model = Project
    form_class = ProjectForm
    template_name = "projects/project_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        if (
            form.instance.scope == Project.Scope.DEPARTMENT
            and not self.request.user.can_manage_department_projects
        ):
            raise PermissionDenied(
                _(
                    "Only the Head of Department can manage department-wide projects."
                )
            )

        messages.success(
            self.request,
            _("Project '%(title)s' updated successfully.")
            % {"title": form.instance.title},
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("projects:detail", kwargs={"pk": self.object.pk})


class ProjectDeleteView(ProjectManagePermissionMixin, DeleteView):
    """
    Deletes a project if the user has management permissions.
    """

    model = Project
    template_name = "projects/project_confirm_delete.html"
    success_url = reverse_lazy("projects:list")

    def form_valid(self, form):
        messages.success(
            self.request,
            _("Project '%(title)s' has been deleted.")
            % {"title": self.object.title},
        )
        return super().form_valid(form)