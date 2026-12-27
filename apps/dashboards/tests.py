from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.projects.models import Project
from apps.tasks.models import Task
from apps.accounts.models import Department

User = get_user_model()

class DashboardRBACTests(TestCase):
    def setUp(self):
        self.department = Department.objects.create(name="Sistemas y Computación", code="SyC")
        
        
        self.sub_director = User.objects.create_user(
            username="sub_dir",
            email="subdir@example.edu",
            password="Password123!",
            role=User.Role.SUB_DIRECTOR,
        )
        self.sub_director.departments.add(self.department)

        self.head_cs = User.objects.create_user(
            username="head_cs",
            email="headcs@example.edu",
            password="Password123!",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.head_cs.departments.add(self.department)

        self.contrib_cs = User.objects.create_user(
            username="contrib_cs",
            email="contribcs@example.edu",
            password="Password123!",
            role=User.Role.CONTRIBUTOR,
        )
        self.contrib_cs.departments.add(self.department)

    def test_dashboard_redirects_by_role(self):
        self.client.force_login(self.sub_director)
        resp = self.client.get(reverse("dashboards:home"))
        self.assertRedirects(resp, reverse("dashboards:sub_director"))

        self.client.force_login(self.head_cs)
        resp = self.client.get(reverse("dashboards:home"))
        self.assertRedirects(resp, reverse("dashboards:head_of_department"))

        self.client.force_login(self.contrib_cs)
        resp = self.client.get(reverse("dashboards:home"))
        self.assertRedirects(resp, reverse("dashboards:contributor"))

    def test_head_of_department_forbidden_from_sub_director_dashboard(self):
        self.client.force_login(self.head_cs)
        resp = self.client.get(reverse("dashboards:sub_director"))
        self.assertEqual(resp.status_code, 403)

    def test_sub_director_dashboard_renders_department_breakdown(self):
        self.client.force_login(self.sub_director)
        resp = self.client.get(reverse("dashboards:sub_director"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Sistemas y Computación")
        self.assertContains(resp, "SyC")

class DashboardsBaseTestCase(TestCase):
    """Shared fixtures for dashboard routing, permissions, and aggregation tests."""

    def setUp(self):
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)
        self.tomorrow = self.today + timedelta(days=1)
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

        # Department projects
        self.dept_active = Project.objects.create(
            title="Department Strategy",
            scope=Project.Scope.DEPARTMENT,
            status=Project.Status.ACTIVE,
            owner=self.head,
            due_date=self.yesterday,  # Overdue
            department=self.department,
        )
        self.dept_completed = Project.objects.create(
            title="Past Accreditation",
            scope=Project.Scope.DEPARTMENT,
            status=Project.Status.COMPLETED,
            owner=self.head,
            due_date=self.yesterday,  # Completed, so NOT overdue
            department=self.department,
        )

        # Individual projects
        self.teacher_project = Project.objects.create(
            title="Teacher Research",
            scope=Project.Scope.INDIVIDUAL,
            status=Project.Status.ACTIVE,
            owner=self.teacher,
            due_date=self.tomorrow,
            department=self.department,
        )
        self.contrib_project = Project.objects.create(
            title="Student Lab Guide",
            scope=Project.Scope.INDIVIDUAL,
            status=Project.Status.PLANNING,
            owner=self.contributor,
            department=self.department,
        )

        # Tasks
        self.task_overdue_contrib = Task.objects.create(
            project=self.dept_active,
            title="Overdue report",
            status=Task.Status.IN_PROGRESS,
            assigned_to=self.contributor,
            created_by=self.head,
            due_date=self.yesterday,
        )
        self.task_todo_contrib = Task.objects.create(
            project=self.contrib_project,
            title="Draft syllabus",
            status=Task.Status.TODO,
            assigned_to=self.contributor,
            created_by=self.contributor,
            due_date=self.tomorrow,
        )
        self.task_done_contrib = Task.objects.create(
            project=self.dept_active,
            title="Completed survey",
            status=Task.Status.DONE,
            assigned_to=self.contributor,
            created_by=self.head,
            due_date=self.yesterday,
        )
        self.task_other_teacher = Task.objects.create(
            project=self.teacher_project,
            title="Private teacher task",
            status=Task.Status.REVIEW,
            assigned_to=self.teacher,
            created_by=self.teacher,
        )


class DashboardRedirectViewTests(DashboardsBaseTestCase):
    """Tests for root entry point role-based redirects."""

    def test_anonymous_user_redirected_to_login(self):
        url = reverse("dashboards:home")
        response = self.client.get(url)
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={url}"
        )

    def test_head_of_department_redirected_to_head_dashboard(self):
        self.client.force_login(self.head)
        response = self.client.get(reverse("dashboards:home"))
        self.assertRedirects(
            response, reverse("dashboards:head_of_department")
        )

    def test_other_roles_redirected_to_contributor_dashboard(self):
        for user in (self.teacher, self.contributor, self.viewer):
            self.client.force_login(user)
            response = self.client.get(reverse("dashboards:home"))
            self.assertRedirects(
                response, reverse("dashboards:contributor")
            )


class HeadOfDepartmentDashboardViewTests(DashboardsBaseTestCase):
    """Tests for Head of Department dashboard access control and metrics."""

    def setUp(self):
        super().setUp()
        self.url = reverse("dashboards:head_of_department")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={self.url}"
        )

    def test_forbidden_for_non_head_roles(self):
        for user in (self.teacher, self.contributor, self.viewer):
            self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 403)

    def test_head_dashboard_context_aggregations(self):
        self.client.force_login(self.head)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response, "dashboards/head_of_department.html"
        )

        # Verify project stats
        project_stats = response.context["project_stats"]
        self.assertEqual(project_stats["total"], 4)
        self.assertEqual(project_stats["department"], 2)
        self.assertEqual(project_stats["individual"], 2)
        self.assertEqual(project_stats["active"], 2)
        self.assertEqual(project_stats["completed"], 1)
        self.assertEqual(project_stats["overdue"], 1)

        # Verify task stats
        task_stats = response.context["task_stats"]
        self.assertEqual(task_stats["total"], 4)
        self.assertEqual(task_stats["todo"], 1)
        self.assertEqual(task_stats["in_progress"], 1)
        self.assertEqual(task_stats["review"], 1)
        self.assertEqual(task_stats["done"], 1)
        self.assertEqual(task_stats["overdue"], 1)

        # Verify lists
        self.assertEqual(
            set(response.context["department_projects"]),
            {self.dept_active, self.dept_completed},
        )
        self.assertEqual(
            list(response.context["overdue_tasks"]),
            [self.task_overdue_contrib],
        )
        self.assertEqual(len(response.context["recent_users"]), 4)


class ContributorDashboardViewTests(DashboardsBaseTestCase):
    """Tests for Contributor dashboard access control and user-scoped data."""

    def setUp(self):
        super().setUp()
        self.url = reverse("dashboards:contributor")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={self.url}"
        )

    def test_contributor_dashboard_context_is_user_scoped(self):
        self.client.force_login(self.contributor)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboards/contributor.html")

        # Task stats only include tasks assigned to the contributor
        task_stats = response.context["task_stats"]
        self.assertEqual(task_stats["total"], 3)
        self.assertEqual(task_stats["todo"], 1)
        self.assertEqual(task_stats["in_progress"], 1)
        self.assertEqual(task_stats["review"], 0)
        self.assertEqual(task_stats["done"], 1)
        self.assertEqual(task_stats["overdue"], 1)

        # my_tasks excludes DONE tasks and other users' tasks
        my_tasks = list(response.context["my_tasks"])
        self.assertIn(self.task_overdue_contrib, my_tasks)
        self.assertIn(self.task_todo_contrib, my_tasks)
        self.assertNotIn(self.task_done_contrib, my_tasks)
        self.assertNotIn(self.task_other_teacher, my_tasks)

        # overdue_tasks only contains contributor's overdue unfinished tasks
        self.assertEqual(
            list(response.context["overdue_tasks"]),
            [self.task_overdue_contrib],
        )

        # my_projects includes owned/member projects, NOT teacher's private project
        my_projects = list(response.context["my_projects"])
        self.assertIn(self.contrib_project, my_projects)
        self.assertNotIn(self.teacher_project, my_projects)

        # department_projects shows department-wide projects
        dept_projects = set(response.context["department_projects"])
        self.assertEqual(dept_projects, {self.dept_active, self.dept_completed})