from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView, View

from apps.accounts.models import Department
from apps.accounts.permissions import (
    HeadOfDepartmentRequiredMixin,
    SubDirectorRequiredMixin,
)

import calendar
from collections import defaultdict
from apps.projects.views import get_visible_projects_for_user
from apps.accounts.models import CustomUser
from apps.projects.models import Project
from apps.tasks.models import Task
from .models import DepartmentEvent

User = get_user_model()


class DashboardRedirectView(LoginRequiredMixin, View):
    """
    Root entry point that routes authenticated users to the appropriate
    dashboard based on their role.
    """

    def get(self, request, *args, **kwargs):
        user = request.user
        if user.is_sub_director or user.is_admin_role:
            return redirect(reverse("dashboards:sub_director"))
        if user.is_head_of_department:
            return redirect(reverse("dashboards:head_of_department"))
        return redirect(reverse("dashboards:contributor"))


class SubDirectorDashboardView(SubDirectorRequiredMixin, TemplateView):
    """
    Organization-wide dashboard for Sub-Directors and Admins.
    Shows global metrics and a breakdown comparing every department.
    """

    template_name = "dashboards/sub_director.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()

        project_stats = Project.objects.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(status=Project.Status.ACTIVE)),
            completed=Count("id", filter=Q(status=Project.Status.COMPLETED)),
            overdue=Count(
                "id",
                filter=Q(due_date__lt=today)
                & ~Q(status__in=[Project.Status.COMPLETED, Project.Status.ARCHIVED]),
            ),
        )

        task_stats = Task.objects.aggregate(
            total=Count("id"),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            overdue=Count(
                "id",
                filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE),
            ),
        )

        department_breakdown = Department.objects.filter(is_active=True).annotate(
            total_projects=Count("projects", distinct=True),
            active_projects=Count(
                "projects",
                filter=Q(projects__status=Project.Status.ACTIVE),
                distinct=True,
            ),
            completed_projects=Count(
                "projects",
                filter=Q(projects__status=Project.Status.COMPLETED),
                distinct=True,
            ),
            overdue_tasks=Count(
                "projects__tasks",
                filter=Q(projects__tasks__due_date__lt=today)
                & ~Q(projects__tasks__status=Task.Status.DONE),
                distinct=True,
            ),
        )

        context.update(
            {
                "project_stats": project_stats,
                "task_stats": task_stats,
                "department_breakdown": department_breakdown,
                "overdue_tasks": (
                    Task.objects.select_related(
                        "project", "project__department", "assigned_to"
                    )
                    .filter(due_date__lt=today)
                    .exclude(status=Task.Status.DONE)
                    .order_by("due_date")[:10]
                ),
            }
        )
        return context


class HeadOfDepartmentDashboardView(HeadOfDepartmentRequiredMixin, TemplateView):
    """
    Executive overview dashboard restricted to the Head of Department.
    Aggregates department-wide and individual project/task metrics.
    """

    template_name = "dashboards/head_of_department.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        user_departments = self.request.user.departments.all()

        # Scoped strictly to the Head of Department's department(s)
        all_projects = Project.objects.select_related("owner", "department").filter(
            department__in=user_departments
        )
        dept_projects = all_projects.filter(scope=Project.Scope.DEPARTMENT)

        project_stats = all_projects.aggregate(
            total=Count("id"),
            department=Count("id", filter=Q(scope=Project.Scope.DEPARTMENT)),
            individual=Count("id", filter=Q(scope=Project.Scope.INDIVIDUAL)),
            active=Count("id", filter=Q(status=Project.Status.ACTIVE)),
            completed=Count("id", filter=Q(status=Project.Status.COMPLETED)),
            overdue=Count(
                "id",
                filter=Q(due_date__lt=today)
                & ~Q(status__in=[Project.Status.COMPLETED, Project.Status.ARCHIVED]),
            ),
        )

        dept_tasks = Task.objects.filter(project__department__in=user_departments)

        task_stats = dept_tasks.aggregate(
            total=Count("id"),
            todo=Count("id", filter=Q(status=Task.Status.TODO)),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            review=Count("id", filter=Q(status=Task.Status.REVIEW)),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            overdue=Count(
                "id",
                filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE),
            ),
        )

        context.update(
            {
                "project_stats": project_stats,
                "task_stats": task_stats,
                "department_projects": dept_projects[:10],
                "overdue_tasks": (
                    dept_tasks.select_related("project", "assigned_to")
                    .filter(due_date__lt=today)
                    .exclude(status=Task.Status.DONE)
                    .order_by("due_date")[:10]
                ),
                "recent_users": (
                    User.objects.filter(
                        is_active=True, departments__in=user_departments
                    )
                    .distinct()
                    .order_by("-created_at")[:5]
                ),
            }
        )
        return context


class ContributorDashboardView(LoginRequiredMixin, TemplateView):
    """
    Personal workspace dashboard for contributors, teachers, supervisors, and viewers.
    Displays assigned tasks, owned/member projects, and visible department projects.
    """

    template_name = "dashboards/contributor.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()
        user_departments = user.departments.all()

        my_tasks = (
            Task.objects.select_related("project", "project__department")
            .filter(assigned_to=user)
            .order_by("due_date", "-priority")
        )

        task_stats = my_tasks.aggregate(
            total=Count("id"),
            todo=Count("id", filter=Q(status=Task.Status.TODO)),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            review=Count("id", filter=Q(status=Task.Status.REVIEW)),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            overdue=Count(
                "id",
                filter=Q(due_date__lt=today) & ~Q(status=Task.Status.DONE),
            ),
        )

        my_projects = (
            Project.objects.select_related("owner", "department")
            .filter(Q(owner=user) | Q(members=user))
            .distinct()
            .order_by("-created_at")
        )

        # Only show DEPARTMENT-scoped projects within the user's own department(s)
        dept_projects = Project.objects.select_related("owner", "department").filter(
            scope=Project.Scope.DEPARTMENT,
            department__in=user_departments,
        )[:5]

        context.update(
            {
                "task_stats": task_stats,
                "my_tasks": my_tasks.exclude(status=Task.Status.DONE)[:10],
                "overdue_tasks": my_tasks.filter(due_date__lt=today).exclude(
                    status=Task.Status.DONE
                )[:5],
                "my_projects": my_projects[:10],
                "department_projects": dept_projects,
                "task_status_choices": Task.Status.choices,
            }
        )
        return context
    
class DepartmentCalendarTVView(LoginRequiredMixin, TemplateView):
    template_name = "dashboards/tv_calendar.html"

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["dashboards/partials/tv_calendar_content.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()

        year = int(self.request.GET.get("year", today.year))
        month = int(self.request.GET.get("month", today.month))

        # Department scoping: TV/Viewer sees only their department(s)
        if user.is_admin_role or user.is_sub_director:
            departments = user.departments.filter(is_active=True)
            if not departments.exists():
                from apps.accounts.models import Department
                departments = Department.objects.filter(is_active=True)
        else:
            departments = user.departments.filter(is_active=True)

        visible_projects = get_visible_projects_for_user(user)

        # 1. Tasks due this month
        month_tasks = Task.objects.filter(
            project__in=visible_projects,
            due_date__year=year,
            due_date__month=month,
        ).select_related("project", "assigned_to")

        # 2. Student visits & general events this month
        month_events = DepartmentEvent.objects.filter(
            department__in=departments,
            date__year=year,
            date__month=month,
            is_recurring_yearly=False,
        )

        # 3. Recurring yearly events (e.g., manual birthdays)
        recurring_events = DepartmentEvent.objects.filter(
            department__in=departments,
            date__month=month,
            is_recurring_yearly=True,
        )

        # 4. Automatic user birthdays in this month
        birthday_users = CustomUser.objects.filter(
            departments__in=departments,
            is_active=True,
            birth_date__month=month,
        ).distinct()

        # Group items by day number (1..31)
        day_items = defaultdict(list)
        todays_birthdays = []

        for task in month_tasks:
            day_items[task.due_date.day].append({
                "kind": "TASK",
                "title": task.title,
                "subtitle": task.project.title,
                "status": task.status,
            })

        for ev in month_events:
            day_items[ev.date.day].append({
                "kind": ev.event_type,  # STUDENT_VISIT, BIRTHDAY, or GENERAL
                "title": ev.title,
                "subtitle": ev.location or "",
                "time": ev.start_time,
            })
            if ev.event_type == DepartmentEvent.EventType.BIRTHDAY and ev.date.day == today.day and month == today.month:
                todays_birthdays.append(ev.title)

        for ev in recurring_events:
            day_items[ev.date.day].append({
                "kind": ev.event_type,
                "title": ev.title,
                "subtitle": ev.location or "",
                "time": ev.start_time,
            })
            if ev.event_type == DepartmentEvent.EventType.BIRTHDAY and ev.date.day == today.day and month == today.month:
                todays_birthdays.append(ev.title)

        for b_user in birthday_users:
            full_name = b_user.get_full_name() or b_user.username
            day_items[b_user.birth_date.day].append({
                "kind": "BIRTHDAY",
                "title": f"Birthday: {full_name}",
                "subtitle": "",
            })
            if b_user.birth_date.day == today.day and month == today.month:
                todays_birthdays.append(full_name)

        # Build calendar weeks matrix: list of lists of dicts
        cal = calendar.Calendar(firstweekday=6)  # Start on Sunday
        weeks = []
        for week in cal.monthdayscalendar(year, month):
            week_data = []
            for day_num in week:
                week_data.append({
                    "day": day_num,
                    "is_today": (year == today.year and month == today.month and day_num == today.day),
                    "items": day_items.get(day_num, []) if day_num != 0 else [],
                })
            weeks.append(week_data)

        # Previous / Next month navigation
        prev_month, prev_year = (12, year - 1) if month == 1 else (month - 1, year)
        next_month, next_year = (1, year + 1) if month == 12 else (month + 1, year)

        context.update({
            "today": today,
            "current_year": year,
            "current_month": month,
            "month_name": calendar.month_name[month],
            "departments": departments,
            "weeks": weeks,
            "todays_birthdays": todays_birthdays,
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
        })
        return context