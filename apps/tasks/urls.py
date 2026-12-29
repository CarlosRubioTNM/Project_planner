from django.urls import path
from . import views

app_name = "tasks"

urlpatterns = [
    path("", views.TaskListView.as_view(), name="list"),
    path(
        "project/<int:project_pk>/create/",
        views.TaskCreateView.as_view(),
        name="create",
    ),
    path("<int:pk>/", views.TaskDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.TaskUpdateView.as_view(), name="edit"),
    path(
        "<int:pk>/status/",
        views.TaskStatusUpdateView.as_view(),
        name="update_status",
    ),
    path("<int:pk>/delete/", views.TaskDeleteView.as_view(), name="delete"),
    path(
        "<int:pk>/quick-status/",
        views.TaskQuickStatusUpdateView.as_view(),
        name="quick_status",
    ),
]