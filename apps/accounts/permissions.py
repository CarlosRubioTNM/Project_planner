from functools import wraps
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

from .models import CustomUser


def user_has_role(user, allowed_roles: tuple[str, ...] | set[str]) -> bool:
    """
    Pure helper to check whether an authenticated user holds one of the allowed roles.
    Superusers always pass admin-level checks unless explicitly handled otherwise.
    """
    if not user or not user.is_authenticated:
        return False
    return user.role in allowed_roles


# ==============================================================================
# Class-Based View (CBV) Mixins
# ==============================================================================


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Base mixin for class-based views requiring specific user roles.

    Usage:
        class MyView(RoleRequiredMixin, ListView):
            allowed_roles = (CustomUser.Role.TEACHER, CustomUser.Role.SUPERVISOR)
    """

    allowed_roles: tuple[str, ...] = ()
    permission_denied_message: str = (
        "You do not have permission to access this resource."
    )

    def test_func(self) -> bool:
        user = self.request.user
        if not self.allowed_roles:
            return False
        return user_has_role(user, self.allowed_roles)

    def handle_no_permission(self):
        # Redirect unauthenticated users to login; return 403 Forbidden for unauthorized users
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)


class HeadOfDepartmentRequiredMixin(RoleRequiredMixin):
    """
    Restricts access strictly to the Head of Department.
    Used for creating, editing, and deleting department-wide projects
    and viewing the Head of Department dashboard.
    """

    allowed_roles = (CustomUser.Role.HEAD_OF_DEPARTMENT,)
    permission_denied_message = (
        "Only the Head of Department can perform this action."
    )


class AdminRequiredMixin(RoleRequiredMixin):
    """
    Restricts access to Admin users or Django superusers.
    """

    permission_denied_message = "Administrator privileges are required."

    def test_func(self) -> bool:
        user = self.request.user
        return user.is_authenticated and user.is_admin_role


class CanCreateIndividualProjectMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Allows any role permitted by `CustomUser.can_create_individual_projects`
    (everyone except Viewers by default).
    """

    permission_denied_message = (
        "Your current role does not allow creating projects."
    )

    def test_func(self) -> bool:
        user = self.request.user
        return user.is_authenticated and user.can_create_individual_projects

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(self.permission_denied_message)


class ContributorDashboardMixin(RoleRequiredMixin):
    """
    Allows access to roles that participate in tasks/projects via the
    contributor-oriented dashboard.
    """

    allowed_roles = (
        CustomUser.Role.CONTRIBUTOR,
        CustomUser.Role.TEACHER,
        CustomUser.Role.SUPERVISOR,
    )
    permission_denied_message = (
        "You do not have access to the contributor dashboard."
    )

class SubDirectorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return (
            self.request.user.is_authenticated
            and (self.request.user.is_sub_director or self.request.user.is_admin_role)
        )


# ==============================================================================
# Function-Based View (FBV) Decorators
# ==============================================================================


def role_required(*allowed_roles: str):
    """
    Decorator for function-based views (including HTMX endpoints) requiring
    one or more specific roles.

    Usage:
        @login_required
        @role_required(CustomUser.Role.HEAD_OF_DEPARTMENT)
        def create_department_project(request):
            ...
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(
            request: HttpRequest, *args, **kwargs
        ) -> HttpResponse:
            if not request.user.is_authenticated:
                raise PermissionDenied("Authentication required.")
            if not user_has_role(request.user, set(allowed_roles)):
                raise PermissionDenied(
                    "You do not have permission to perform this action."
                )
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator


def head_of_department_required(view_func):
    """
    Shortcut decorator restricting a function-based view to the Head of Department.
    """
    return role_required(CustomUser.Role.HEAD_OF_DEPARTMENT)(view_func)

