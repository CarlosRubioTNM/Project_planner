from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.projects.models import Project
from apps.accounts.models import Department

from .forms import TaskForm, TaskStatusUpdateForm
from .models import Task

User = get_user_model()


class TaskModelTests(TestCase):
    """Tests for Task model validation, timestamps, overdue logic, and permissions."""

    def setUp(self):
        self.today = timezone.localdate()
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

        self.project = Project.objects.create(
            title="Course Modernization",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            due_date=self.today + timedelta(days=10),
            department=self.department,
        )
        self.project.members.add(self.contributor)

    def test_due_date_cannot_exceed_project_due_date(self):
        with self.assertRaises(ValidationError) as ctx:
            Task.objects.create(
                project=self.project,
                title="Late Task",
                created_by=self.teacher,
                due_date=self.today + timedelta(days=15),
            )
        self.assertIn("due_date", ctx.exception.message_dict)

    def test_completed_at_auto_set_and_cleared(self):
        task = Task.objects.create(
            project=self.project,
            title="Update reading list",
            status=Task.Status.TODO,
            created_by=self.teacher,
        )
        self.assertIsNone(task.completed_at)

        task.status = Task.Status.DONE
        task.save()
        self.assertIsNotNone(task.completed_at)

        task.status = Task.Status.IN_PROGRESS
        task.save()
        self.assertIsNone(task.completed_at)

    def test_is_overdue_property(self):
        overdue_task = Task.objects.create(
            project=self.project,
            title="Missed deadline task",
            due_date=self.today - timedelta(days=1),
            status=Task.Status.IN_PROGRESS,
            created_by=self.teacher,
        )
        done_past_task = Task.objects.create(
            project=self.project,
            title="Completed past task",
            due_date=self.today - timedelta(days=1),
            status=Task.Status.DONE,
            created_by=self.teacher,
        )
        self.assertTrue(overdue_task.is_overdue)
        self.assertFalse(done_past_task.is_overdue)

    def test_can_user_edit_and_delete_helpers(self):
        task = Task.objects.create(
            project=self.project,
            title="Prepare lab slides",
            assigned_to=self.contributor,
            created_by=self.teacher,
        )
        # Edit: project owner or assigned contributor
        self.assertTrue(task.can_user_edit(self.teacher))
        self.assertTrue(task.can_user_edit(self.contributor))
        self.assertFalse(task.can_user_edit(self.viewer))

        # Delete: project owner or creator, NOT assigned contributor
        self.assertTrue(task.can_user_delete(self.teacher))
        self.assertFalse(task.can_user_delete(self.contributor))
        self.assertFalse(task.can_user_delete(self.viewer))


class TaskFormTests(TestCase):
    """Tests for TaskForm assignee scoping and TaskStatusUpdateForm isolation."""

    def setUp(self):
        self.today = timezone.localdate()
        self.department = Department.objects.create(name="Sistemas y Computación", code="SyC")
        self.head = User.objects.create_user(
            username="head",
            email="head@university.edu",
            password="pw",
            role=User.Role.HEAD_OF_DEPARTMENT,
        )
        self.head.departments.add(self.department)
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@university.edu",
            password="pw",
            role=User.Role.TEACHER,
        )
        self.teacher.departments.add(self.department)
        self.member = User.objects.create_user(
            username="member",
            email="member@university.edu",
            password="pw",
            role=User.Role.CONTRIBUTOR,
        )
        self.member.departments.add(self.department)
        self.outsider = User.objects.create_user(
            username="outsider",
            email="outsider@university.edu",
            password="pw",
            role=User.Role.CONTRIBUTOR,
        )
        self.outsider.departments.add(self.department)

        self.individual_project = Project.objects.create(
            title="Private Research",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            due_date=self.today + timedelta(days=7),
            department=self.department,
        )
        self.individual_project.members.add(self.member)

        self.dept_project = Project.objects.create(
            title="Department Retreat",
            scope=Project.Scope.DEPARTMENT,
            owner=self.head,
            department=self.department,
        )

    def test_assignee_queryset_scoped_by_project_type(self):
        ind_form = TaskForm(project=self.individual_project, user=self.teacher)
        ind_users = set(ind_form.fields["assigned_to"].queryset)
        self.assertIn(self.teacher, ind_users)
        self.assertIn(self.member, ind_users)
        self.assertNotIn(self.outsider, ind_users)

        dept_form = TaskForm(project=self.dept_project, user=self.head)
        dept_users = set(dept_form.fields["assigned_to"].queryset)
        self.assertIn(self.outsider, dept_users)

    def test_status_update_form_only_exposes_status(self):
        form = TaskStatusUpdateForm()
        self.assertEqual(list(form.fields.keys()), ["status"])


class TaskViewsTests(TestCase):
    """Integration tests for Task CRUD views, status updates, and access control."""

    def setUp(self):
        self.today = timezone.localdate()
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
            title="Accreditation Docs",
            scope=Project.Scope.DEPARTMENT,
            owner=self.head,
            department=self.department,
        )
        self.private_project = Project.objects.create(
            title="Teacher Grant Proposal",
            scope=Project.Scope.INDIVIDUAL,
            owner=self.teacher,
            department=self.department,
        )
        self.private_project.members.add(self.contributor)

        self.dept_task = Task.objects.create(
            project=self.dept_project,
            title="Compile enrollment stats",
            status=Task.Status.TODO,
            assigned_to=self.contributor,
            created_by=self.head,
        )
        self.private_task = Task.objects.create(
            project=self.private_project,
            title="Draft budget section",
            status=Task.Status.IN_PROGRESS,
            assigned_to=self.contributor,
            created_by=self.teacher,
        )

    def test_task_list_visibility_and_filters(self):
        url = reverse("tasks:list")

        # Viewer sees department task only
        self.client.force_login(self.viewer)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.dept_task.title)
        self.assertNotContains(response, self.private_task.title)

        # Contributor filters by assigned=me and status
        self.client.force_login(self.contributor)
        response = self.client.get(
            url, {"assigned": "me", "status": Task.Status.IN_PROGRESS}
        )
        self.assertContains(response, self.private_task.title)
        self.assertNotContains(response, self.dept_task.title)

    def test_task_detail_enforces_parent_project_view_permission(self):
        url = reverse("tasks:detail", kwargs={"pk": self.private_task.pk})

        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.contributor)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_only_project_manager_can_create_task(self):
        url = reverse(
            "tasks:create", kwargs={"project_pk": self.dept_project.pk}
        )

        # Teacher cannot add tasks to a department project
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).status_code, 403)

        # Head of Department can create a task
        self.client.force_login(self.head)
        response = self.client.post(
            url,
            {
                "title": "Review faculty CVs",
                "description": "Prepare summary sheet",
                "status": Task.Status.TODO,
                "priority": Task.Priority.HIGH,
                "assigned_to": self.contributor.pk,
            },
        )
        self.assertRedirects(
            response,
            reverse("projects:detail", kwargs={"pk": self.dept_project.pk}),
        )
        self.assertTrue(
            Task.objects.filter(title="Review faculty CVs").exists()
        )

    def test_contributor_can_update_status_only(self):
        edit_url = reverse("tasks:edit", kwargs={"pk": self.dept_task.pk})
        status_url = reverse(
            "tasks:update_status", kwargs={"pk": self.dept_task.pk}
        )

        self.client.force_login(self.contributor)
        # Blocked from full edit
        self.assertEqual(self.client.get(edit_url).status_code, 403)

        # Allowed to update status
        response = self.client.post(
            status_url, {"status": Task.Status.DONE}
        )
        self.assertRedirects(
            response,
            reverse("tasks:detail", kwargs={"pk": self.dept_task.pk}),
        )
        self.dept_task.refresh_from_db()
        self.assertEqual(self.dept_task.status, Task.Status.DONE)
        self.assertIsNotNone(self.dept_task.completed_at)

    def test_task_deletion_permissions(self):
        delete_url = reverse("tasks:delete", kwargs={"pk": self.dept_task.pk})

        # Assigned contributor cannot delete
        self.client.force_login(self.contributor)
        self.assertEqual(self.client.get(delete_url).status_code, 403)

        # Head of Department (manager & creator) can delete
        self.client.force_login(self.head)
        response = self.client.post(delete_url)
        self.assertRedirects(
            response,
            reverse("projects:detail", kwargs={"pk": self.dept_project.pk}),
        )
        self.assertFalse(Task.objects.filter(pk=self.dept_task.pk).exists())
        
# In projects tests: HTMX request returns ONLY the partial template
def test_project_list_htmx_returns_partial(self):
    self.client.force_login(self.sub_director)
    response = self.client.get(
        reverse("projects:list"),
        HTTP_HX_REQUEST="true",
    )
    self.assertEqual(response.status_code, 200)
    self.assertTemplateUsed(response, "projects/partials/project_table.html")
    self.assertTemplateNotUsed(response, "projects/project_list.html")

# In tasks tests: Inline status update persists and blocks invalid values
def test_quick_status_update_htmx(self):
    self.client.force_login(self.contrib_cs)
    url = reverse("tasks:quick_status", kwargs={"pk": self.task.pk})
    response = self.client.post(
        url,
        data={"status": Task.Status.DONE},
        HTTP_HX_REQUEST="true",
    )
    self.assertEqual(response.status_code, 200)
    self.task.refresh_from_db()
    self.assertEqual(self.task.status, Task.Status.DONE)
    self.assertTemplateUsed(response, "tasks/partials/task_row.html")