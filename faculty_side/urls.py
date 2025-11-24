# faculty_side/urls.py
from django.urls import path
from . import views

app_name ="Faculty_size"

urlpatterns = [
    path('dashboard/', views.faculty_dashboard, name='faculty_dashboard'),
    path('view-timetable/', views.view_faculty_timetable, name='view_faculty_timetable'),
    path('request-leave/', views.request_leave, name='request_leave'),
    path('add-info/', views.add_faculty_info, name='add_faculty_info'),
]
