from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, ListView, UpdateView

from .forms import (
    AdminUserChangeForm,
    CustomAuthenticationForm,
    CustomUserRegistrationForm,
    UserProfileForm,
)
from .models import CustomUser
from .permissions import RoleRequiredMixin


class CustomLoginView(LoginView):
    """
    Handles user login and redirects to the appropriate role-based dashboard.
    """

    template_name = "registration/login.html"
    authentication_form = CustomAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self) -> str:
        # Honor ?next=... parameter if present and safe
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to

        user: CustomUser = self.request.user
        if user.is_head_of_department:
            return reverse("dashboards:head_of_department")
        return reverse("dashboards:contributor")


class CustomLogoutView(LogoutView):
    """
    Logs the user out and redirects to the login page.
    Django 5+ requires POST requests for logout by default for CSRF security.
    """

    next_page = reverse_lazy("accounts:login")


class RegisterView(CreateView):
    """
    Public registration view. New accounts default to the VIEWER role
    to prevent privilege escalation.
    """

    model = CustomUser
    form_class = CustomUserRegistrationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("dashboards:contributor")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(
            self.request,
            _("Account created successfully. Welcome to the Project Planner!"),
        )
        return response


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """
    Allows authenticated users to update their own profile information
    without modifying their role or permissions.
    """

    model = CustomUser
    form_class = UserProfileForm
    template_name = "accounts/profile.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        # Always operate on the currently logged-in user
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, _("Your profile has been updated."))
        return super().form_valid(form)


# ==============================================================================
# User & Role Management Views (Head of Department & Admin)
# ==============================================================================


class UserListView(RoleRequiredMixin, ListView):
    """
    Lists department users for oversight by the Head of Department or Admin.
    """

    model = CustomUser
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 25
    allowed_roles = (
        CustomUser.Role.HEAD_OF_DEPARTMENT,
        CustomUser.Role.ADMIN,
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        role_filter = self.request.GET.get("role")
        if role_filter in CustomUser.Role.values:
            queryset = queryset.filter(role=role_filter)
        return queryset


class UserUpdateRoleView(RoleRequiredMixin, UpdateView):
    """
    Allows the Head of Department or Admin to update a user's role or status.
    """

    model = CustomUser
    form_class = AdminUserChangeForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")
    allowed_roles = (
        CustomUser.Role.HEAD_OF_DEPARTMENT,
        CustomUser.Role.ADMIN,
    )

    def form_valid(self, form):
        messages.success(
            self.request,
            _("User '%(username)s' has been updated.")
            % {"username": self.object.username},
        )
        return super().form_valid(form)