# faculty_side/views.py
from django.shortcuts import render, redirect
from django.contrib import messages
from users.decorators import role_required

@role_required(['faculty'])
def faculty_dashboard(request):
    return render(request, 'faculty_dashboard.html')  # <-- correct name

@role_required(['faculty'])
def view_faculty_timetable(request):
    timetable_data = []
    context = {'timetable': timetable_data}
    return render(request, 'view_timetable.html')

@role_required(['faculty'])
def request_leave(request):
    if request.method == "POST":
        leave_date = request.POST.get('leave_date')
        reason = request.POST.get('reason')
        messages.success(request, f"Leave request for {leave_date} submitted successfully!")
        return redirect('request_leave')
    return render(request, 'request_leave.html')

@role_required(['faculty'])
def add_faculty_info(request):
    if request.method == "POST":
        name = request.POST.get('name')
        email = request.POST.get('email')
        department = request.POST.get('department')
        messages.success(request, "Faculty info updated successfully!")
        return redirect('add_faculty_info')
    return render(request, 'add_info.html')
