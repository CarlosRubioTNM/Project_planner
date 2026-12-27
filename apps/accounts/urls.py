from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.CustomLoginView.as_view(), name="login"),
    path("logout/", views.CustomLogoutView.as_view(), name="logout"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("profile/", views.ProfileUpdateView.as_view(), name="profile"),
    path("users/", views.UserListView.as_view(), name="user_list"),
    path(
        "users/<int:pk>/edit/",
        views.UserUpdateRoleView.as_view(),
        name="user_edit",
    ),
]