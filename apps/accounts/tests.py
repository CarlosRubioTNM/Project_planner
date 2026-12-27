from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .forms import CustomUserRegistrationForm, UserProfileForm
from .permissions import head_of_department_required, user_has_role
from .models import Department

User = get_user_model()

class DepartmentAccountTests(TestCase):
    def setUp(self):
        self.dept_cs = Department.objects.create(
            name="Computer Science", code="CS", is_active=True
        )
        self.dept_math = Department.objects.create(
            name="Mathematics", code="MATH", is_active=True
        )
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.edu",
            password="StrongPassword123!",
            role=User.Role.CONTRIBUTOR,
        )
        self.user.departments.add(self.dept_cs)

    def test_register_form_requires_at_least_one_department(self):
        form = CustomUserRegistrationForm(
            data={
                "first_name": "Bob",
                "last_name": "Smith",
                "username": "bobsmith",
                "email": "bob@example.edu",
                "password1": "ComplexPass!123",
                "password2": "ComplexPass!123",
                "departments": [],  # Empty selection must fail
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("departments", form.errors)

    def test_register_form_saves_departments_and_defaults_to_viewer(self):
        form = CustomUserRegistrationForm(
            data={
                "first_name": "Carol",
                "last_name": "Jones",
                "username": "carolj",
                "email": "carol@example.edu",
                "password1": "ComplexPass!123",
                "password2": "ComplexPass!123",
                "departments": [self.dept_cs.pk, self.dept_math.pk],
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        new_user = form.save()
        self.assertEqual(new_user.role, User.Role.VIEWER)
        self.assertEqual(new_user.departments.count(), 2)

    def test_user_update_role_form_blocks_empty_departments(self):
        form = UserProfileForm(
            instance=self.user,
            data={
                "role": User.Role.HEAD_OF_DEPARTMENT,
                "is_active": True,
                "departments": [],  # Must fail validation
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn("departments", form.errors)

class CustomUserModelTests(TestCase):
    """Tests for CustomUser model fields, constraints, and role helper properties."""

    def setUp(self):
        self.head = User.objects.create_user(
            username="head_user",
            email="head@university.edu",
            password="StrongPassword123!",
            first_name="Elena",
            last_name="Rostova",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.teacher = User.objects.create_user(
            username="teacher_user",
            email="teacher@university.edu",
            password="StrongPassword123!",
            role=User.Role.TEACHER,
        )
        self.viewer = User.objects.create_user(
            username="viewer_user",
            email="viewer@university.edu",
            password="StrongPassword123!",
        )

    def test_default_role_is_viewer(self):
        self.assertEqual(self.viewer.role, User.Role.VIEWER)
        self.assertTrue(self.viewer.is_viewer)

    def test_str_representation(self):
        self.assertEqual(
            str(self.head), "Elena Rostova (Head of Department)"
        )
        self.assertEqual(str(self.viewer), "viewer_user (Viewer)")

    def test_role_permission_helpers(self):
        self.assertTrue(self.head.can_manage_department_projects)
        self.assertFalse(self.teacher.can_manage_department_projects)
        self.assertFalse(self.viewer.can_manage_department_projects)

        self.assertTrue(self.head.can_create_individual_projects)
        self.assertTrue(self.teacher.can_create_individual_projects)
        self.assertFalse(self.viewer.can_create_individual_projects)

    def test_multiple_null_institutional_ids_allowed(self):
        # Ensures PostgreSQL compatibility when optional employee_or_student_id is omitted
        u1 = User.objects.create_user(
            username="u1",
            email="u1@university.edu",
            password="pw",
            employee_or_student_id=None,
        )
        u2 = User.objects.create_user(
            username="u2",
            email="u2@university.edu",
            password="pw",
            employee_or_student_id=None,
        )
        self.assertIsNone(u1.employee_or_student_id)
        self.assertIsNone(u2.employee_or_student_id)

    def test_duplicate_email_raises_integrity_error(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    username="duplicate_email_user",
                    email="head@university.edu",
                    password="pw",
                )


class AccountsFormTests(TestCase):
    """Tests for registration and profile update forms."""

    def setUp(self):
        self.dept = Department.objects.create(
            name="Computer Science",
            code="CS",
            is_active=True,
        )

    def test_registration_form_excludes_role_field(self):
        form = CustomUserRegistrationForm()
        self.assertNotIn("role", form.fields)
        self.assertNotIn("is_staff", form.fields)
        self.assertNotIn("is_superuser", form.fields)

    def test_registration_form_cleans_empty_institutional_id_to_none(self):
        form = CustomUserRegistrationForm(
            data={
                "username": "new_student",
                "first_name": "Alex",
                "last_name": "Rivera",
                "email": "Alex.Rivera@university.edu",
                "employee_or_student_id": "   ",
                "password1": "ComplexPass123!",
                "password2": "ComplexPass123!",
                "departments": [self.dept.pk],
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["email"], "alex.rivera@university.edu"
        )
        self.assertIsNone(form.cleaned_data["employee_or_student_id"])

    def test_registration_rejects_duplicate_email_case_insensitive(self):
        User.objects.create_user(
            username="existing",
            email="existing@university.edu",
            password="pw",
        )
        form = CustomUserRegistrationForm(
            data={
                "username": "another",
                "first_name": "Sam",
                "last_name": "Lee",
                "email": "EXISTING@university.edu",
                "password1": "ComplexPass123!",
                "password2": "ComplexPass123!",
                "departments": [self.dept.pk],
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_profile_form_allows_keeping_own_email(self):
        user = User.objects.create_user(
            username="prof",
            email="prof@university.edu",
            password="pw",
            first_name="Maria",
            last_name="Gomez",
        )
        form = UserProfileForm(
            instance=user,
            data={
                "first_name": "Maria",
                "last_name": "Gomez-Ruiz",
                "email": "prof@university.edu",
                "employee_or_student_id": "",
                "departments": [self.dept.pk],
            },
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data["employee_or_student_id"])


class AccountsPermissionsTests(TestCase):
    """Tests for RBAC helper functions and decorators."""

    def setUp(self):
        self.factory = RequestFactory()
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password="pw",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.contributor = User.objects.create_user(
            username="contrib",
            email="contrib@university.edu",
            password="pw",
            role=User.Role.CONTRIBUTOR,
        )

    def test_user_has_role(self):
        self.assertTrue(
            user_has_role(self.head, {User.Role.HEAD_OF_DEPARTMENT})
        )
        self.assertFalse(
            user_has_role(self.contributor, {User.Role.HEAD_OF_DEPARTMENT})
        )

    def test_head_of_department_decorator(self):
        @head_of_department_required
        def dummy_view(request):
            return HttpResponse("OK")

        request_head = self.factory.get("/")
        request_head.user = self.head
        response = dummy_view(request_head)
        self.assertEqual(response.status_code, 200)

        request_contrib = self.factory.get("/")
        request_contrib.user = self.contributor
        with self.assertRaises(PermissionDenied):
            dummy_view(request_contrib)


class AccountsViewsTests(TestCase):
    """Integration tests for login, logout, registration, profile, and user management views."""

    def setUp(self):
        self.department = Department.objects.create(name="Sistemas y Computación", code="SyC")
        self.password = "StrongPass123!"
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password=self.password,
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.head.departments.add(self.department)
        self.contributor = User.objects.create_user(
            username="contrib",
            email="contrib@university.edu",
            password=self.password,
            role=User.Role.CONTRIBUTOR,
        )
        self.contributor.departments.add(self.department)


    def test_login_redirect_by_role(self):
        login_url = reverse("accounts:login")

        # Head of Department redirects to head dashboard
        response = self.client.post(
            login_url, {"username": "head", "password": self.password}
        )
        self.assertRedirects(
            response,
            reverse("dashboards:head_of_department"),
            fetch_redirect_response=False,
        )
        self.client.logout()

        # Contributor redirects to contributor dashboard
        response = self.client.post(
            login_url, {"username": "contrib", "password": self.password}
        )
        self.assertRedirects(
            response,
            reverse("dashboards:contributor"),
            fetch_redirect_response=False,
        )

    def test_register_view_creates_viewer_and_logs_in(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "brand_new_user",
                "first_name": "Jordan",
                "last_name": "Smith",
                "email": "jordan@university.edu",
                "departments": [self.department.pk],
                "employee_or_student_id": "EMP-1001",
                "password1": "VeryStrongPass99!",
                "password2": "VeryStrongPass99!",
                "role": User.Role.HEAD_OF_DEPARTMENT,  # Attempted privilege escalation
            },
        )
        self.assertRedirects(
            response,
            reverse("dashboards:contributor"),
            fetch_redirect_response=False,
        )
        new_user = User.objects.get(username="brand_new_user")
        # Must remain VIEWER regardless of POST payload
        self.assertEqual(new_user.role, User.Role.VIEWER)

    def test_profile_update_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"
        )

    def test_user_list_access_control(self):
        url = reverse("accounts:user_list")

        # Anonymous -> redirected to login
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

        # Contributor -> 403 Forbidden
        self.client.force_login(self.contributor)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

        # Head of Department -> 200 OK
        self.client.force_login(self.head)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_user_update_role_by_head_of_department(self):
        url = reverse("accounts:user_edit", kwargs={"pk": self.contributor.pk})

        # Contributor cannot edit roles
        self.client.force_login(self.contributor)
        self.assertEqual(self.client.get(url).status_code, 403)

        # Head of Department can promote user
        self.client.force_login(self.head)
        response = self.client.post(
            url,
            {
                "username": self.contributor.username,
                "email": self.contributor.email,
                "first_name": self.contributor.first_name,
                "last_name": self.contributor.last_name,
                "role": User.Role.TEACHER,
                "departments": list(self.contributor.departments.values_list("pk", flat=True)),
                "employee_or_student_id": "",
                "is_active": True,
                "is_staff": False,
            },
        )
        self.assertRedirects(response, reverse("accounts:user_list"))
        self.contributor.refresh_from_db()
        self.assertEqual(self.contributor.role, User.Role.TEACHER)