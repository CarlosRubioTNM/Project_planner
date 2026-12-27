from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    UserChangeForm,
    UserCreationForm,
)
from django.utils.translation import gettext_lazy as _

from .models import CustomUser
from .models import Department

User = get_user_model()

class DepartmentRequiredMixin:
    """
    Reusable validation mixin ensuring every user belongs to
    at least one active department.
    """

    def clean_departments(self):
        departments = self.cleaned_data.get("departments")
        if not departments or departments.count() == 0:
            raise forms.ValidationError(
                _("Every user must belong to at least one department.")
            )
        return departments


class CustomUserRegistrationForm(DepartmentRequiredMixin, UserCreationForm):
    """
    Registration form for regular users.
    Security note: `role` is intentionally excluded so users cannot
    self-assign elevated privileges; new accounts default to VIEWER.
    """

    email = forms.EmailField(
        required=True,
        help_text=_("Required. Use your institutional email address."),
    )
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    
    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label=_("Departments"),
        help_text=_("Select at least one department you belong to."),
    )

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "departments",
            "employee_or_student_id",
        )

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                _("A user with this email address already exists.")
            )
        return email

    def clean_employee_or_student_id(self) -> str | None:
        # Convert empty strings to None to avoid PostgreSQL unique constraint collisions
        value = self.cleaned_data.get("employee_or_student_id")
        return value.strip() if value else None


class UserProfileForm(DepartmentRequiredMixin, forms.ModelForm):
    """
    Allows authenticated users to update their own profile information
    without modifying their assigned role or permissions.
    """
    
    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label=_("Departments"),
    )

    class Meta:
        model = CustomUser
        fields = (
            "first_name",
            "last_name",
            "email",
            "departments",
            "employee_or_student_id",
        )

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if (
            CustomUser.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(
                _("This email address is already in use by another account.")
            )
        return email

    def clean_employee_or_student_id(self) -> str | None:
        value = self.cleaned_data.get("employee_or_student_id")
        return value.strip() if value else None


# ==============================================================================
# Admin / Head of Department Forms
# ==============================================================================


class AdminUserCreationForm(DepartmentRequiredMixin, UserCreationForm):
    """
    Used in Django Admin (or internal admin views) to create users
    with an explicit role assignment.
    """
    
    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label=_("Departments"),
    )

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "departments",
            "employee_or_student_id",
        )

    def clean_employee_or_student_id(self) -> str | None:
        value = self.cleaned_data.get("employee_or_student_id")
        return value.strip() if value else None


class AdminUserChangeForm(DepartmentRequiredMixin, UserChangeForm):
    """
    Used in Django Admin (or internal admin views) to update user
    details and role assignments.
    """
    
    departments = forms.ModelMultipleChoiceField(
        queryset=Department.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        label=_("Departments"),
    )

    class Meta:
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "departments",
            "employee_or_student_id",
            "is_active",
            "is_staff",
        )

    def clean_employee_or_student_id(self) -> str | None:
        value = self.cleaned_data.get("employee_or_student_id")
        return value.strip() if value else None
    
class CustomAuthenticationForm(AuthenticationForm):
    """
    Styled login form used by LoginView.
    """

    username = forms.CharField(
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Username", "autofocus": True}
        )
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "Password"}
        )
    )