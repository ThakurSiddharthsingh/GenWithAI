from django.shortcuts import render, redirect
from django.contrib import messages
from users.decorators import role_required

# -------------------------
# Dashboard
# -------------------------
@role_required(['student'])
def student_dashboard(request):
    return render(request, 'student_dashboard.html')


# -------------------------
# Add Elective
# -------------------------
@role_required(['student'])
def add_elective(request):
    if request.method == "POST":
        elective = request.POST.get('elective')
        # TODO: save elective to DB
        messages.success(request, f"Elective '{elective}' added successfully!")
        return redirect('student_side:add_elective')  # use namespace here
    return render(request, 'add_elective.html')


# -------------------------
# View Timetable
# -------------------------
@role_required(['student'])
def view_student_timetable(request):
    timetable_data = []  # Placeholder for timetable info
    context = {'timetable': timetable_data}
    return render(request, 'view_student_timetable.html', context)
