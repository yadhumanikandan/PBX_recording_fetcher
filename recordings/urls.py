from django.urls import path, re_path
from . import views

app_name = 'recordings'

urlpatterns = [
    # Auth
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Management (superuser only)
    path('manage/', views.manage_panel, name='manage_panel'),
    path('manage/users/create/', views.manage_create_user, name='manage_create_user'),
    path('manage/users/<int:user_id>/edit/', views.manage_edit_user, name='manage_edit_user'),
    path('manage/users/<int:user_id>/delete/', views.manage_delete_user, name='manage_delete_user'),
    path('manage/extensions/', views.manage_extensions, name='manage_extensions'),
    path('manage/extensions/<int:mapping_id>/edit/', views.manage_edit_extension, name='manage_edit_extension'),
    path('manage/extensions/<int:mapping_id>/delete/', views.manage_delete_extension, name='manage_delete_extension'),

    # Recordings
    path('', views.index, name='index'),
    path('day/<str:date_str>/', views.day_detail, name='day_detail'),
    re_path(
        r'^day/(?P<date_str>\d{8})/play/(?P<filename>[\w\-\.]+\.wav)$',
        views.serve_recording,
        name='serve_recording',
    ),
]
