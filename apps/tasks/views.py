from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)
from django.views import View
from django.http import HttpResponseBadRequest

from apps.projects.models import Project
from apps.projects.views import get_visible_projects_for_user
from .forms import TaskForm, TaskStatusUpdateForm
from .models import Task


class TaskListView(LoginRequiredMixin, ListView):
    """
    Lists tasks visible to the authenticated user.
    Supports optional GET filters: ?status=..., ?priority=..., ?assigned=me
    """

    model = Task
    template_name = "tasks/task_list.html"
    context_object_name = "tasks"
    paginate_by = 20

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["tasks/partials/task_table.html"]
        return [self.template_name]

    def get_queryset(self):
        visible_projects = get_visible_projects_for_user(self.request.user)
        qs = (
            Task.objects.select_related("project", "project__department", "assigned_to")
            .filter(project__in=visible_projects)
        )

        # Existing filters
        status = self.request.GET.get("status")
        priority = self.request.GET.get("priority")
        assigned = self.request.GET.get("assigned")

        if status:
            qs = qs.filter(status=status)
        if priority:
            qs = qs.filter(priority=priority)
        if assigned == "me":
            qs = qs.filter(assigned_to=self.request.user)

        return qs.order_by("due_date", "-priority")


class TaskDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """
    Displays full details for a single task, enforcing parent project view permissions.
    """

    model = Task
    template_name = "tasks/task_detail.html"
    context_object_name = "task"
    permission_denied_message = _("You do not have permission to view this task.")

    def get_queryset(self):
        visible_projects = get_visible_projects_for_user(self.request.user)
        return Task.objects.select_related(
            "project", "project__department", "assigned_to", "created_by"
        ).filter(project__in=visible_projects)

    def test_func(self) -> bool:
        task: Task = self.get_object()
        return task.project.can_user_view(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["can_edit"] = self.object.can_user_edit(user)
        context["can_manage_project"] = self.object.project.can_user_manage(user)
        context["can_delete"] = self.object.can_user_delete(user)
        return context


class TaskCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """
    Creates a new task inside a specific project.
    Only users who can manage the parent project may create tasks in it.
    """

    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"
    permission_denied_message = _(
        "You do not have permission to add tasks to this project."
    )

    def dispatch(self, request, *args, **kwargs):
        self.project = get_object_or_404(Project, pk=kwargs["project_pk"])
        return super().dispatch(request, *args, **kwargs)

    def test_func(self) -> bool:
        return self.project.can_user_manage(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["project"] = self.project
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.project = self.project
        form.instance.created_by = self.request.user
        messages.success(
            self.request,
            _("Task '%(title)s' created successfully.")
            % {"title": form.instance.title},
        )
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.project
        return context

    def get_success_url(self) -> str:
        return reverse("projects:detail", kwargs={"pk": self.project.pk})


class TaskUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """
    Full edit view for a task. Restricted to users who can manage the parent project.
    """

    model = Task
    form_class = TaskForm
    template_name = "tasks/task_form.html"
    permission_denied_message = _(
        "You do not have permission to edit this task's details."
    )

    def test_func(self) -> bool:
        task: Task = self.get_object()
        return task.project.can_user_manage(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["project"] = self.object.project
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["project"] = self.object.project
        return context

    def form_valid(self, form):
        messages.success(
            self.request,
            _("Task '%(title)s' updated successfully.")
            % {"title": form.instance.title},
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("tasks:detail", kwargs={"pk": self.object.pk})


class TaskStatusUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """
    Lightweight view allowing assigned contributors (or project managers)
    to update only the task's status (TODO -> IN_PROGRESS -> REVIEW -> DONE).
    """

    model = Task
    form_class = TaskStatusUpdateForm
    template_name = "tasks/task_status_form.html"
    permission_denied_message = _(
        "You do not have permission to update this task's status."
    )

    def test_func(self) -> bool:
        task: Task = self.get_object()
        return task.can_user_edit(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def form_valid(self, form):
        messages.success(
            self.request,
            _("Task '%(title)s' status updated to %(status)s.")
            % {
                "title": form.instance.title,
                "status": form.instance.get_status_display(),
            },
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        next_url = self.request.POST.get("next") or self.request.GET.get("next")
        if next_url:
            return next_url
        return reverse("tasks:detail", kwargs={"pk": self.object.pk})


class TaskDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """
    Deletes a task if the user can manage the parent project or created the task.
    """

    model = Task
    template_name = "tasks/task_confirm_delete.html"
    permission_denied_message = _(
        "You do not have permission to delete this task."
    )

    def test_func(self) -> bool:
        task: Task = self.get_object()
        return task.can_user_delete(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)

    def form_valid(self, form):
        messages.success(
            self.request,
            _("Task '%(title)s' has been deleted.")
            % {"title": self.object.title},
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("projects:detail", kwargs={"pk": self.object.project.pk})
    
class TaskQuickStatusUpdateView(LoginRequiredMixin, View):
    """Updates a task's status inline via HTMX and returns the updated <tr>."""

    def post(self, request, pk, *args, **kwargs):
        visible_projects = get_visible_projects_for_user(request.user)
        task = get_object_or_404(
            Task.objects.select_related("project", "project__department"),
            pk=pk,
            project__in=visible_projects,
        )

        new_status = request.POST.get("status")
        valid_statuses = {choice[0] for choice in Task.Status.choices}
        if new_status not in valid_statuses:
            return HttpResponseBadRequest("Invalid task status.")

        task.status = new_status
        task.save(update_fields=["status", "updated_at"])

        return render(
            request,
            "tasks/partials/task_row.html",
            {
                "task": task,
                "task_status_choices": Task.Status.choices,
            },
        )