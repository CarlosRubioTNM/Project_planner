from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import ProjectForm
from .models import Project
from apps.accounts.models import Department

User = get_user_model()

class MultiDepartmentProjectVisibilityTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.dept_cs = Department.objects.create(name="Sistemas y Computación", code="SyC")
        self.dept_math = Department.objects.create(name="Ciencias Básicas", code="CB")
        self.sub_director = User.objects.create_user(
            username="sub_dir",
            email="subdir@example.edu",
            password="Password123!",
            role=User.Role.SUB_DIRECTOR,
        )
        self.sub_director.departments.add(self.dept_cs)

        self.head_cs = User.objects.create_user(
            username="head_cs",
            email="headcs@example.edu",
            password="Password123!",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.head_cs.departments.add(self.dept_cs)

        self.contrib_cs = User.objects.create_user(
            username="contrib_cs",
            email="contribcs@example.edu",
            password="Password123!",
            role=User.Role.CONTRIBUTOR,
        )
        self.contrib_cs.departments.add(self.dept_cs)

        self.cs_project = Project.objects.create(
            title="CS Curriculum Update",
            department=self.dept_cs,
            scope=Project.Scope.DEPARTMENT,
            status=Project.Status.ACTIVE,
            owner=self.head_cs,
            start_date=self.today,
            due_date=self.today + timedelta(days=30),
        )
        self.math_project = Project.objects.create(
            title="Math Lab Renovation",
            department=self.dept_math,
            scope=Project.Scope.DEPARTMENT,
            status=Project.Status.ACTIVE,
            owner=self.sub_director,
            start_date=self.today,
            due_date=self.today + timedelta(days=45),
        )

    def test_head_of_department_cannot_see_other_department_project(self):
        self.client.force_login(self.head_cs)

        # List view contains only CS project
        list_resp = self.client.get(reverse("projects:list"))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, self.cs_project.title)
        self.assertNotContains(list_resp, self.math_project.title)

        # Direct detail access to MATH project is blocked (404 from queryset scoping)
        detail_resp = self.client.get(
            reverse("projects:detail", kwargs={"pk": self.math_project.pk})
        )
        self.assertEqual(detail_resp.status_code, 404)

    def test_sub_director_sees_all_departments_and_can_filter(self):
        self.client.force_login(self.sub_director)

        all_resp = self.client.get(reverse("projects:list"))
        self.assertEqual(all_resp.status_code, 200)
        self.assertContains(all_resp, self.cs_project.title)
        self.assertContains(all_resp, self.math_project.title)

        # Filter to MATH only
        filtered_resp = self.client.get(
            reverse("projects:list") + f"?department={self.dept_math.pk}"
        )
        self.assertNotContains(filtered_resp, self.cs_project.title)
        self.assertContains(filtered_resp, self.math_project.title)

    def test_project_form_blocks_unauthorized_department(self):
        form = ProjectForm(
            user=self.contrib_cs,
            data={
                "title": "Cross-Dept Attempt",
                "description": "Should fail",
                "department": self.dept_math.pk,  # contrib_cs is only in CS
                "scope": Project.Scope.INDIVIDUAL,
                "status": Project.Status.ACTIVE,
                "start_date": self.today,
                "due_date": self.today + timedelta(days=10),
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn("department", form.errors)

class ProjectModelTests(TestCase):
    """Tests for Project model validation, scoping rules, and helper methods."""

    def setUp(self):
        self.department = Department.objects.create(name="Sistemas y Computación", code="SyC")
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password="StrongPassword123!",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@university.edu",
            password="StrongPassword123!",
            role=User.Role.TEACHER,
        )
        self.contributor = User.objects.create_user(
            username="contrib",
            email="contrib@university.edu",
            password="StrongPassword123!",
            role=User.Role.CONTRIBUTOR,
        )
        self.viewer = User.objects.create_user(
            username="viewer",
            email="viewer@university.edu",
            password="StrongPassword123!",
            role=User.Role.VIEWER,
        )
        self.admin = User.objects.create_user(
            username="admin_user",
            email="admin@university.edu",
            password="StrongPassword123!",
            role=User.Role.ADMIN,
        )
        
        

    def test_head_can_create_department_project(self):
        project = Project.objects.create(
            title="Annual Curriculum Review",
            scope=Project.Scope.DEPARTMENT,
            owner=self.head,
            department=self.department,
        )
        self.assertTrue(project.is_department_project)
        self.assertEqual(
            str(project), "Annual Curriculum Review (Department)"
        )

    def test_non_head_cannot_own_department_project(self):
        with self.assertRaises(ValidationError) as ctx:
            Project.objects.create(
                title="Unauthorized Dept Project",
                scope=Project.Scope.DEPARTMENT,
                owner=self.teacher,
                department=self.department,
            )
        self.assertIn("scope", ctx.exception.message_dict)

    def test_due_date_cannot_be_before_start_date(self):
        today = timezone.localdate()
        with self.assertRaises(ValidationError) as ctx:
            Project.objects.create(
                title="Invalid Dates",
                scope=Project.Scope.INDIVIDUAL,
                owner=self.teacher,
                start_date=today,
                due_date=today - timedelta(days=1),
                department=self.department,
            )
        self.assertIn("due_date", ctx.exception.message_dict)

    def test_is_overdue_property(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        tomorrow = timezone.localdate() + timedelta(days=1)

        overdue_proj = Project.objects.create(
            title="Late Project",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            due_date=yesterday,
            status=Project.Status.ACTIVE,
            department=self.department,
        )
        completed_proj = Project.objects.create(
            title="Done Project",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            due_date=yesterday,
            status=Project.Status.COMPLETED,
            department=self.department,
        )
        future_proj = Project.objects.create(
            title="Upcoming Project",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            due_date=tomorrow,
            status=Project.Status.PLANNING,
            department=self.department,
        )

        self.assertTrue(overdue_proj.is_overdue)
        self.assertFalse(completed_proj.is_overdue)
        self.assertFalse(future_proj.is_overdue)

    def test_can_user_view_and_manage_permissions(self):
        dept_project = Project.objects.create(
            title="Department Accreditation",
            scope=Project.Scope.DEPARTMENT,
            owner=self.head,
            department=self.department,
        )
        private_project = Project.objects.create(
            title="Teacher Research Notes",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            department=self.department,
        )
        
        private_project.members.add(self.contributor)

        # Department project: everyone authenticated can view; only Head can manage
        self.assertTrue(dept_project.can_user_view(self.viewer))
        self.assertTrue(dept_project.can_user_view(self.contributor))
        self.assertTrue(dept_project.can_user_manage(self.head))
        self.assertFalse(dept_project.can_user_manage(self.teacher))
        self.assertFalse(dept_project.can_user_manage(self.admin))

        # Individual project: owner, members, Head, Admin can view; only owner or Admin can manage
        self.assertTrue(private_project.can_user_view(self.teacher))
        self.assertTrue(private_project.can_user_view(self.contributor))
        self.assertTrue(private_project.can_user_view(self.head))
        self.assertFalse(private_project.can_user_view(self.viewer))

        self.assertTrue(private_project.can_user_manage(self.teacher))
        self.assertTrue(private_project.can_user_manage(self.admin))
        self.assertFalse(private_project.can_user_manage(self.contributor))
        self.assertFalse(private_project.can_user_manage(self.head))


class ProjectFormTests(TestCase):
    """Tests for role-based scope restrictions and date validation in ProjectForm."""

    def setUp(self):
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password="pw",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@university.edu",
            password="pw",
            role=User.Role.TEACHER,
        )

    def test_scope_choices_restricted_for_non_head(self):
        form_teacher = ProjectForm(user=self.teacher)
        teacher_choices = [c[0] for c in form_teacher.fields["scope"].choices]
        self.assertEqual(teacher_choices, [Project.Scope.INDIVIDUAL])

        form_head = ProjectForm(user=self.head)
        head_choices = [c[0] for c in form_head.fields["scope"].choices]
        self.assertIn(Project.Scope.DEPARTMENT, head_choices)
        self.assertIn(Project.Scope.INDIVIDUAL, head_choices)

    def test_non_head_cannot_submit_department_scope(self):
        form = ProjectForm(
            user=self.teacher,
            data={
                "title": "Tampered Scope Project",
                "description": "Trying to bypass UI",
                "scope": Project.Scope.DEPARTMENT,
                "status": Project.Status.PLANNING,
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn("scope", form.errors)

    def test_form_rejects_due_date_before_start_date(self):
        today = timezone.localdate()
        form = ProjectForm(
            user=self.teacher,
            data={
                "title": "Bad Timeline",
                "scope": Project.Scope.INDIVIDUAL,
                "status": Project.Status.PLANNING,
                "start_date": today,
                "due_date": today - timedelta(days=3),
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn("due_date", form.errors)


class ProjectViewsTests(TestCase):
    """Integration tests for Project CRUD views, scoping, and access control."""

    def setUp(self):
        self.department = Department.objects.create(name="Sistemas y Computación", code="SyC")
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password="StrongPassword123!",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.head.departments.add(self.department)
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@university.edu",
            password="StrongPassword123!",
            role=User.Role.TEACHER,
        )
        self.teacher.departments.add(self.department)
        self.contributor = User.objects.create_user(
            username="contrib",
            email="contrib@university.edu",
            password="StrongPassword123!",
            role=User.Role.CONTRIBUTOR,
        )
        self.contributor.departments.add(self.department)
        self.viewer = User.objects.create_user(
            username="viewer",
            email="viewer@university.edu",
            password="StrongPassword123!",
            role=User.Role.VIEWER,
        )
        self.viewer.departments.add(self.department)

        self.dept_project = Project.objects.create(
            title="Department Strategy 2027",
            scope=Project.Scope.DEPARTMENT,
            status=Project.Status.ACTIVE,
            owner=self.head,
            department=self.department,
        )
        self.teacher_project = Project.objects.create(
            title="AI Lab Course Update",
            scope=Project.Scope.INDIVIDUAL,
            status=Project.Status.PLANNING,
            owner=self.teacher,
            department=self.department,
        )
        
        

    def test_project_list_visibility_scoping(self):
        url = reverse("projects:list")

        # Viewer sees department project, NOT teacher's individual project
        self.client.force_login(self.viewer)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.dept_project.title)
        self.assertNotContains(response, self.teacher_project.title)

        # Teacher sees both department project and own project
        self.client.force_login(self.teacher)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.dept_project.title)
        self.assertContains(response, self.teacher_project.title)

    def test_project_list_filters_by_scope_and_status(self):
        self.client.force_login(self.head)
        url = reverse("projects:list")

        response = self.client.get(url, {"scope": Project.Scope.DEPARTMENT})
        self.assertContains(response, self.dept_project.title)
        self.assertNotContains(response, self.teacher_project.title)

        response = self.client.get(url, {"status": Project.Status.PLANNING})
        self.assertNotContains(response, self.dept_project.title)
        self.assertContains(response, self.teacher_project.title)

    def test_project_detail_enforces_view_permission(self):
        url = reverse("projects:detail", kwargs={"pk": self.teacher_project.pk})

        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_viewer_cannot_create_project(self):
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("projects:create"))
        self.assertEqual(response.status_code, 403)

    def test_teacher_creates_individual_project(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("projects:create"),
            {
                "title": "Database Syllabus Revision",
                "description": "Update PostgreSQL labs",
                "scope": Project.Scope.INDIVIDUAL,
                "status": Project.Status.ACTIVE,
                "department": self.department.pk
            },
        )
        project = Project.objects.get(title="Database Syllabus Revision")
        self.assertEqual(project.owner, self.teacher)
        self.assertEqual(project.scope, Project.Scope.INDIVIDUAL)
        self.assertRedirects(
            response, reverse("projects:detail", kwargs={"pk": project.pk})
        )

    def test_head_creates_department_project(self):
        self.client.force_login(self.head)
        response = self.client.post(
            reverse("projects:create"),
            {
                "title": "New Lab Equipment Procurement",
                "description": "Department-wide upgrade",
                "scope": Project.Scope.DEPARTMENT,
                "status": Project.Status.PLANNING,
                "department": self.department.pk,
            },
        )
        project = Project.objects.get(title="New Lab Equipment Procurement")
        self.assertEqual(project.owner, self.head)
        self.assertEqual(project.scope, Project.Scope.DEPARTMENT)
        self.assertRedirects(
            response, reverse("projects:detail", kwargs={"pk": project.pk})
        )

    def test_only_head_can_edit_or_delete_department_project(self):
        edit_url = reverse(
            "projects:edit", kwargs={"pk": self.dept_project.pk}
        )
        delete_url = reverse(
            "projects:delete", kwargs={"pk": self.dept_project.pk}
        )

        # Teacher is blocked from editing or deleting department projects
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.get(delete_url).status_code, 403)

        # Head of Department can edit and delete
        self.client.force_login(self.head)
        response = self.client.post(
            edit_url,
            {
                "title": "Department Strategy 2027 (Updated)",
                "description": "Updated goals",
                "scope": Project.Scope.DEPARTMENT,
                "status": Project.Status.ACTIVE,
                "department": self.department.pk,
            },
        )
        self.assertRedirects(
            response,
            reverse("projects:detail", kwargs={"pk": self.dept_project.pk}),
        )
        self.dept_project.refresh_from_db()
        self.assertEqual(
            self.dept_project.title, "Department Strategy 2027 (Updated)"
        )

        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse("projects:list"))
        self.assertFalse(Project.objects.filter(pk=self.dept_project.pk).exists())