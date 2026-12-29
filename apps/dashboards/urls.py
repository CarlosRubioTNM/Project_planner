from django.urls import path
from . import views

app_name = "dashboards"

urlpatterns = [
    path("", views.DashboardRedirectView.as_view(), name="home"),
    path(
        "sub-director/",
        views.SubDirectorDashboardView.as_view(),
        name="sub_director",
    ),
    path(
        "head/",
        views.HeadOfDepartmentDashboardView.as_view(),
        name="head_of_department",
    ),
    path(
        "contributor/",
        views.ContributorDashboardView.as_view(),
        name="contributor",
    ),
    path(
        "calendar-tv/", 
        views.DepartmentCalendarTVView.as_view(), 
        name="calendar_tv"
    ),
]