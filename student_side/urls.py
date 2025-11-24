from django.urls import path
from . import views

app_name = 'student_side'

urlpatterns = [
    path('dashboard/', views.student_dashboard, name='student_dashboard'),
    path('add-elective/', views.add_elective, name='add_elective'),
    path('view-timetable/', views.view_student_timetable, name='view_student_timetable'),
]
