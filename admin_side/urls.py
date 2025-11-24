from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

app_name = 'admin_side'


urlpatterns = [
    # --- 1. Main Dashboard Links ---
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('students/', views.student_management, name='student_management'),
    path('faculty/', views.faculty_management, name='faculty_management'), # Main link for Faculty Overview/List
    path('tasks/', views.admin_tasks, name='admin_tasks'),                  # Main link for Admin Tasks Overview
    
    # --- 2. Timetable Generation (Cleaned Path) ---
    # Moved under the main tasks prefix for better organization
    path('tasks/generate-timetable/', views.generate_timetable, name='generate_timetable'),
    path('tasks/view-timetable/', views.view_timetable, name='view_timetable'),
    path('logout/', views.logout_view, name='logout'),

    # --- 3. Department Management (Grouped under tasks) ---
    path('tasks/departments/', views.manage_departments, name='manage_departments'),
    path('tasks/departments/view/', views.view_departments, name='view_departments'), 
    path('tasks/departments/import/', views.import_departments, name='import_departments'),
    # CORRECTED PATH: Added 'tasks/departments/' prefix for logical grouping
    path('tasks/departments/delete/<int:dept_id>/', views.delete_department, name='delete_department'),

    # --- 4. Course Management -------
    path('tasks/courses/', views.manage_courses, name='manage_courses'),
    path('tasks/courses/import/', views.import_courses, name='import_courses'),
    path('tasks/courses/view/', views.view_courses, name='view_courses'),
    
    # This path is now consistent with the others
    path('tasks/courses/delete/<int:course_id>/', views.delete_course, name='delete_course'),
    


    # --- 5. Faculty Management -------

    path('tasks/facultymanagement/', views.manage_faculty, name='manage_faculty'),  # form with Add button
    path('tasks/facultymanagement/view/', views.view_faculty, name='view_faculty'),        # view list of all faculty
    path('tasks/facultymanagement/import/', views.import_faculty, name='import_faculty'),  # import page
    path("delete/<int:faculty_id>/", views.delete_faculty, name="delete_faculty"),

    # Other paths...

    
    # --- 6. Special Requests ---
    path('tasks/requests/', views.special_requests, name='special_requests'),
    path('tasks/requests/view/<int:request_id>/', views.view_request, name='view_request'),
    path('ajax/load-semesters/', views.load_semesters, name='ajax_load_semesters'),
    path('ajax/load-faculty/', views.load_faculty, name='ajax_load_faculty'),

    # --- 7. Semester Management (Grouped under tasks) ---
    path('tasks/semesters/', views.manage_semesters, name='manage_semesters'),
    # CORRECTED PATH: Added 'tasks/' prefix
    path('tasks/semesters/import/', views.import_semesters, name='import_semesters'),
    path('tasks/semesters/view/', views.view_semesters, name='view_semesters'),
    path('tasks/semesters/delete/<int:sem_id>/', views.delete_semester, name='delete_semester'),

    # --- 8. Meetings, Rooms, Sections ---
    path('tasks/meetings/', views.add_meetings, name='add_meetings'),
    path('tasks/meetings/import/', views.import_meetings, name='import_meetings'),
    path('tasks/meetings/view/', views.view_meetings, name='view_meetings'),
     path('delete-meeting/<str:meeting_id>/', views.delete_meeting, name='delete_meeting'),

    path("tasks/rooms/", views.add_rooms, name="add_rooms"), 
    path('tasks/rooms/list/', views.view_rooms, name='view_rooms'),
    path('tasks/rooms/import/', views.import_rooms, name='import_rooms'),
    # path("tasks/rooms/add/", views.add_room, name="add_room")


    path('tasks/sections/', views.add_section, name='add_section'),
    
    # path('academic-requests/', views.spec, name='request_list'),
    path('courses/delete/<int:course_id>/', views.delete_course, name='delete_course'),

    # ------------urls for section 
    
    path('tasks/sections/view/', views.section_list, name='view_sections'),
    path('tasks/sections/import/', views.import_sections, name='import_sections'),
    
    
]