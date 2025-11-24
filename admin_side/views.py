from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.contrib.auth import get_user_model
import csv
from .models import Department, Semester, Course,Faculty,AcademicRequest,Section,Meeting
from .forms import CustomUserCreationForm , CourseForm,FacultyForm,AcademicRequestForm,SectionForm,MeetingForm
from users.decorators import role_required
from django.http import HttpResponse
from .models import Room
from .forms import RoomForm
from AITTGen.timetable_solver import solver
from django.contrib.auth import logout
from admin_side.models import TimetableEntry
from datetime import datetime
from AITTGen.timetable_solver import solver
import tempfile, os





User = get_user_model()


# ---------------------- Admin Dashboard ----------------------
@role_required(['admin'])
def admin_dashboard(request):
    return render(request, 'admin_dashboard.html')


def logout_view(request):
    if request.method == 'POST':
        logout(request)  # This ends the user session
        return redirect('homepage')  # Redirect to homepage
    else:
        return redirect('admin_side:admin_dashboard')
    

# ---------------------- Student Management ----------------------
@role_required(['admin'])
def student_management(request):
    users = User.objects.filter(role__iexact='Student')
    form = CustomUserCreationForm()

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "User added successfully!")
            return redirect('admin_side:student_management')
        messages.error(request, "Please correct the errors below.")

    return render(request, 'admin_student_management.html', {'users': users, 'form': form})


# ---------------------- Faculty Management ----------------------
@role_required(['admin'])
def faculty_management(request):
    users = User.objects.filter(role__iexact='Faculty')
    form = CustomUserCreationForm()

    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'Faculty'
            user.save()
            messages.success(request, "Faculty added successfully!")
            return redirect('admin_side:faculty_management')
        messages.error(request, "Please correct the errors below.")

    return render(request, 'admin_faculty_management.html', {'users': users, 'form': form})


# ---------------------- Departments ----------------------
@role_required(['admin'])
def manage_departments(request):
    if request.method == 'POST':
        dept_id = request.POST.get('dept_id')
        name = request.POST.get('name')
        if dept_id and name:
            Department.objects.create(dept_id=dept_id, name=name)
            messages.success(request, f"Department {name} added successfully!")
            return redirect('admin_side:manage_departments')

    departments = Department.objects.all()
    return render(request, 'manage_departments.html', {'departments': departments})


@role_required(['admin'])
def view_departments(request):
    departments = Department.objects.all()
    return render(request, 'view_departments.html', {'departments': departments})


@role_required(['admin'])
def delete_department(request, dept_id):
    """
    Deletes a department via AJAX POST request.
    Requires CSRF token in the request headers.
    """
    if request.method == 'POST':
        dept = get_object_or_404(Department, id=dept_id)
        dept.delete()
        return JsonResponse({'success': True})
    return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)


@role_required(['admin'])
def import_departments(request):
    message = ""
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        if not csv_file.name.endswith('.csv'):
            message = "Please upload a CSV file."
        else:
            file_data = csv_file.read().decode('utf-8').splitlines()
            reader = csv.reader(file_data)
            for row in reader:
                if len(row) != 2:
                    continue
                dept_id, name = row
                Department.objects.get_or_create(dept_id=dept_id.strip(), name=name.strip())
            message = "Departments imported successfully."
    return render(request, 'import_departments.html', {'message': message})


# ---------------------- Semesters ----------------------
@role_required(['admin'])
def manage_semesters(request):
    departments = Department.objects.all()
    semesters = Semester.objects.all()

    if request.method == "POST":
        sem_number = request.POST.get('sem_number')
        dept_id = request.POST.get('department_id')

        if sem_number and dept_id:
            try:
                sem_number = int(sem_number)
                department = Department.objects.get(id=dept_id)
                Semester.objects.create(sem_number=sem_number, department=department)
                messages.success(request, f"Semester {sem_number} added successfully!")
            except Exception as e:
                messages.error(request, f"Error adding semester: {e}")
            return redirect('admin_side:manage_semesters')

    return render(request, 'manage_semesters.html', {'departments': departments, 'semesters': semesters})


@role_required(['admin'])
def import_semesters(request):
    message = ""
    if request.method == "POST" and request.FILES.get("csv_file"):

        csv_file = request.FILES["csv_file"]
        file_data = csv_file.read().decode("utf-8-sig").splitlines()
        reader = csv.reader(file_data)
        

        next(reader, None)  # skip header row

        added, skipped = 0, 0

        for row in reader:
            if len(row) != 3:
                skipped += 1
                continue

            sem_id, sem_number, dept_name = row

            sem_number = sem_number.strip()
            dept_name = dept_name.strip()

            try:
                department = Department.objects.get(name=dept_name)
                Semester.objects.get_or_create(
                    sem_number=int(sem_number),
                    department=department
                )
                added += 1

            except Department.DoesNotExist:
                skipped += 1

        message = f"✅ {added} semesters imported — ⚠ {skipped} skipped."

    return render(request, "import_semesters.html", {"message": message})




# ---------------------- View Courses ----------------------
@role_required(['admin'])
def view_courses(request):
    """
    Display all courses for the admin.
    Optional: filter by department or semester.
    """
    courses = Course.objects.all()

    # Optional filters
    dept_filter = request.GET.get('department')
    sem_filter = request.GET.get('semester')

    if dept_filter:
        courses = courses.filter(department__name=dept_filter)
    if sem_filter:
        courses = courses.filter(semester__sem_number=sem_filter)

    context = {
        'courses': courses,
        'departments': Department.objects.all(),  # for filter dropdown
        'semesters': range(1, 9),                # assuming semesters 1-8
        'title': 'View Courses'
    }
    return render(request, 'view_courses.html', context)


@role_required(['admin'])
def view_semesters(request):
    """
    Display all semesters for the admin.
    Optional: filter by department
    """
    semesters = Semester.objects.all()

    dept_filter = request.GET.get('department')
    if dept_filter:
        semesters = semesters.filter(department__name=dept_filter)

    context = {
        'semesters': semesters,
        'departments': Department.objects.all(),
        'title': 'View Semesters'
    }
    return render(request, 'view_semesters.html', context)



@role_required(['admin'])
def delete_semester(request, sem_id):
    """
    Deletes a semester via AJAX POST request.
    Requires CSRF token in the request headers.
    """
    if request.method == "POST":
        try:
            sem = Semester.objects.get(sem_id=sem_id)
            sem.delete()
            return JsonResponse({'success': True})
        except Semester.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Semester not found.'}, status=404)
    return JsonResponse({'success': False, 'error': 'Invalid request.'}, status=400)


# ---------------------- Other Admin Pages ----------------------
@role_required(['admin'])
def admin_tasks(request):
    return render(request, 'admin_tasks.html')



@role_required(['admin'])
def manage_courses(request):
    form = CourseForm(request.POST or None)
    courses = Course.objects.all()

    # Filter by department if selected (using ID for reliability)
    department_filter = request.GET.get('department')
    if department_filter:
        courses = courses.filter(department__id=department_filter)

    # Filter by semester if selected (using ID for reliability)
    semester_filter = request.GET.get('semester')
    if semester_filter:
        courses = courses.filter(semester__id=semester_filter)

    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, "Course added successfully!")
            
            # CRITICAL FIX: Added the 'admin_side:' namespace
            return redirect('admin_side:manage_courses')
        else:
            messages.error(request, "Please correct the errors below.")

    context = {
        'title': 'Manage Courses',
        'form': form,
        'courses': courses,
        'departments': Department.objects.all(),  # for filter dropdown
        'semesters': Semester.objects.all(), # Pass semester objects for the dropdown
    }
    return render(request, 'manage_courses.html', context)


@role_required(['admin'])
def import_courses(request):
    """
    CSV format expected (header row required):
    Course ID,Course Name,Department,Semester,Credit,Instruction Mode,Curriculum,Capacity
    """
    message = ""
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]
        if not csv_file.name.lower().endswith(".csv"):
            messages.error(request, "Please upload a CSV file.")
            return redirect('admin_side:manage_courses')

        # Read and parse CSV
        file_data = csv_file.read().decode("utf-8").splitlines()
        import csv
        reader = csv.reader(file_data)

        # Skip header if present
        header = next(reader, None)
        # Allow header variations - if header looks like a row, you may want to inspect it
        # But we'll assume header is present and move on.

        added, skipped = 0, 0
        for i, row in enumerate(reader, start=2):  # start=2 to indicate CSV row number
            # Expecting exactly 8 columns as per the format
            if len(row) < 8:
                skipped += 1
                print(f"SKIP (bad columns) row {i}: {row}")
                continue

            courseid = row[0].strip()
            name = row[1].strip()
            dept_name = row[2].strip()
            sem_val = row[3].strip()
            credit_val = row[4].strip()
            instruction_mode = row[5].strip().lower()
            curriculum_mode = row[6].strip().lower()
            capacity_val = row[7].strip()

            # Basic validation
            if not (courseid and name and dept_name and sem_val):
                skipped += 1
                print(f"SKIP (missing required) row {i}: {row}")
                continue

            try:
                department = Department.objects.get(name__iexact=dept_name)
            except Department.DoesNotExist:
                skipped += 1
                print(f"SKIP (dept not found) row {i}: {dept_name}")
                continue

            # Semester lookup: sem_val may be numeric like '1' or textual
            try:
                sem_number = int(sem_val)
            except ValueError:
                # try extracting numbers if semester column contains extra text
                try:
                    sem_number = int(''.join(ch for ch in sem_val if ch.isdigit()))
                except Exception:
                    skipped += 1
                    print(f"SKIP (invalid semester) row {i}: {sem_val}")
                    continue

            try:
                semester = Semester.objects.get(sem_number=sem_number, department=department)
            except Semester.DoesNotExist:
                skipped += 1
                print(f"SKIP (semester not found) row {i}: dept={dept_name}, sem={sem_number}")
                continue

            # Convert numeric fields safely
            try:
                credit = int(credit_val) if credit_val else 0
            except ValueError:
                credit = 0

            try:
                capacity = int(capacity_val) if capacity_val else 0
            except ValueError:
                capacity = 0

            # Validate choices for instruction_mode and curriculum_mode
            instruction_mode = instruction_mode if instruction_mode in dict(Course.INSTRUCTION_CHOICES) else 'theory'
            curriculum_mode = curriculum_mode if curriculum_mode in dict(Course.CURRICULUM_CHOICES) else 'major'

            # Create or update
            obj, created = Course.objects.update_or_create(
                courseid=courseid,
                defaults={
                    'course_name': name,
                    'department': department,
                    'semester': semester,
                    'credit': credit,
                    'instruction_mode': instruction_mode,
                    'curriculum_mode': curriculum_mode,
                    'capacity': capacity,
                }
            )
            if created:
                added += 1
            else:
                # if you prefer not to count updates as added, just increment nothing
                added += 1

        message = f"✅ {added} courses imported — ⚠ {skipped} skipped."
        messages.success(request, message)
        return redirect('admin_side:manage_courses')

    return render(request, "import_courses.html")




@role_required(['admin'])
def manage_faculty(request):
    courses = Course.objects.all()
    faculty_list = Faculty.objects.all()

    if request.method == 'POST':
        faculty_id = request.POST.get('faculty_id')
        name = request.POST.get('name')
        role = request.POST.get('role')
        pref1 = request.POST.get('preference1') or None
        pref2 = request.POST.get('preference2') or None
        pref3 = request.POST.get('preference3') or None

        faculty = Faculty(
            faculty_id=faculty_id,
            name=name,
            role=role,
            preference1=Course.objects.get(id=pref1) if pref1 else None,
            preference2=Course.objects.get(id=pref2) if pref2 else None,
            preference3=Course.objects.get(id=pref3) if pref3 else None,
        )
        faculty.save()
        return redirect('admin_side:manage_faculty')

    return render(request, 'manage_faculty.html', {
        'courses': courses,
        'faculty_list': faculty_list,
    })

@role_required(['admin'])
def view_faculty(request):
    faculties = Faculty.objects.all()  # fetch all faculty records
    return render(request, 'view_faculty.html', {'faculties': faculties})


@role_required(['admin'])
def delete_faculty(request, faculty_id):
    faculty = get_object_or_404(Faculty, id=faculty_id)
    faculty.delete()
    messages.success(request, "Faculty deleted successfully ✅")
    return redirect("admin_side:view_faculty")

@role_required(['admin'])
def import_faculty(request):
    message = ""

    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]

        # Must be CSV file
        if not csv_file.name.endswith(".csv"):
            messages.error(request, "❌ Please upload a valid CSV file.")
            return redirect("admin_side:import_faculty")

        # Read file
        file_data = csv_file.read().decode("utf-8").splitlines()
        reader = csv.reader(file_data)

        added = 0
        skipped = 0
        first = True  # To skip header

        for row in reader:
            # Skip header row
            if first:
                first = False
                continue

            # Expected: 6 columns (ID, Name, Role, Pref1, Pref2, Pref3)
            if len(row) < 3:
                skipped += 1
                continue

            faculty_id = row[0].strip()
            name = row[1].strip()
            role = row[2].strip()

            pref1 = row[3].strip() if len(row) > 3 else ""
            pref2 = row[4].strip() if len(row) > 4 else ""
            pref3 = row[5].strip() if len(row) > 5 else ""

            # Helper to fetch Course by courseid
            def get_course(cid):
                if cid:
                    try:
                        return Course.objects.get(courseid=cid)
                    except Course.DoesNotExist:
                        return None
                return None

            try:
                Faculty.objects.create(
                    faculty_id=faculty_id,
                    name=name,
                    role=role,
                    preference1=get_course(pref1),
                    preference2=get_course(pref2),
                    preference3=get_course(pref3),
                )
                added += 1
            except Exception as e:
                print("ERROR:", e)
                skipped += 1

        messages.success(request, f"✅ {added} faculty imported — ⚠ {skipped} skipped.")
        return redirect("admin_side:manage_faculty")

    return render(request, "import_faculty.html")





@role_required(['admin'])
def special_requests(request):
    if request.method == 'POST':
        form = AcademicRequestForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('admin_side:special_requests')
    else:
        form = AcademicRequestForm()

    requests = AcademicRequest.objects.all()
    return render(request, 'special_requests.html', {'requests': requests, 'form': form})

@role_required(['admin'])
def load_semesters(request):
    dept_id = request.GET.get('department')
    if dept_id:
        semesters = Semester.objects.filter(department_id=dept_id).order_by('sem_number')
    else:
        semesters = Semester.objects.none()
    return render(request, 'semester_dropdown.html', {'semesters': semesters})



@role_required(['admin'])
def load_faculty(request):
    # Fetch all faculty, ordered by name
    faculties = Faculty.objects.all().order_by('name')
    return render(request, 'faculty_dropdown.html', {'faculties': faculties})


@role_required(['admin'])
def view_request(request, request_id):
    academic_request = get_object_or_404(AcademicRequest, pk=request_id)
    return render(request, 'view_request.html', {'request_obj': academic_request})


# ---------------------- ADD MEETINGS (MANUAL + LIST) ----------------------
@role_required(['admin'])
def add_meetings(request):
    if request.method == 'POST':
        form = MeetingForm(request.POST)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Meeting saved.")
                return redirect('admin_side:add_meetings')
            except Exception as e:
                messages.error(request, f"Error saving meeting: {e}")
        else:
            messages.error(request, "Please correct the form errors.")
    else:
        form = MeetingForm()

    meetings = Meeting.objects.all().order_by('day', 'slot_start')  # <-- updated

    return render(request, 'add_meetings.html', {'form': form, 'meetings': meetings})



def parse_time(t):
    t = t.strip().lower()

    # remove dots in a.m. / p.m.
    t = t.replace(".", "")

    # Normalize: "2 p m" or "2pm" or "2 p.m." → "2pm"
    t = t.replace(" ", "")

    # Try 24-hour format (09:00)
    try:
        return datetime.strptime(t, "%H:%M").time()
    except:
        pass

    # Try 12-hour format "2pm"
    try:
        return datetime.strptime(t, "%I%p").time()
    except:
        pass

    # Try "2:50pm"
    try:
        return datetime.strptime(t, "%I:%M%p").time()
    except:
        pass

    raise ValueError("Invalid time format: " + t)

def normalize_block(block):
    if block is None:
        return None
    b = block.strip().lower()
    mapping = {"core": "core", "elective": "elective", "break": "break"}
    return mapping.get(b)


def normalize_day(day):
    if day is None:
        return None
    return day.strip().capitalize()


@role_required(['admin'])
def import_meetings(request):
    if request.method == 'POST':

        # FIX: Match the HTML input name
        uploaded_file = request.FILES.get('csv_file')

        if not uploaded_file:
            messages.error(request, "No file uploaded!")
            return redirect('admin_side:add_meetings')

        decoded_file = uploaded_file.read().decode('utf-8').splitlines()
        reader = csv.DictReader(decoded_file)

        added = 0
        skipped = 0

        for row in reader:
            try:
                meeting_id = row["ID"].strip()

                day = normalize_day(row["Day"])
                if day not in dict(Meeting.DAY_CHOICES):
                    raise ValueError(f"Invalid day: {day}")

                block = normalize_block(row["Block"])
                if block not in dict(Meeting.BLOCK_CHOICES):
                    raise ValueError(f"Invalid block type: {block}")

                slot_start = parse_time(row["Start"])
                slot_end   = parse_time(row["End"])

                Meeting.objects.create(
                    meeting_id=meeting_id,
                    day=day,
                    slot_start=slot_start,
                    slot_end=slot_end,
                    block_type=block
                )
                added += 1

            except Exception as e:
                print("ERROR:", e, "| ROW:", row)
                skipped += 1

        messages.success(request, f"✅ {added} meetings imported — ⚠ {skipped} skipped.")
        return redirect('admin_side:add_meetings')

    return render(request, 'import_meetings.html')


@role_required(['admin'])
def view_meetings(request):
    meetings = Meeting.objects.all().order_by('day', 'slot_start')
    return render(request, 'view_meetings.html', {'meetings': meetings})


@role_required(['admin'])
def delete_meeting(request, meeting_id):
    meeting = get_object_or_404(Meeting, meeting_id=meeting_id)
    try:
        meeting.delete()
        messages.success(request, f"Meeting {meeting_id} deleted successfully.")
    except Exception as e:
        messages.error(request, f"Error deleting meeting: {e}")
    return redirect('admin_side:view_meetings')


@role_required(['admin'])

@role_required(['admin'])
def add_rooms(request):
    courses = Course.objects.all()  # fetch all courses for dropdown

    if request.method == 'POST':
        room_id = request.POST.get('room_id')
        category = request.POST.get('category')
        capacity = request.POST.get('capacity')
        selected_courses = request.POST.getlist('courses')  # list of course IDs

        if Room.objects.filter(room_id=room_id).exists():
            messages.error(request, 'Room with this ID already exists!')
        else:
            room = Room.objects.create(room_id=room_id, category=category, capacity=capacity)
            
            # Assign selected courses to the Room
            if selected_courses:
                room.courses.set(selected_courses)
            
            messages.success(request, 'Room added successfully!')

        return redirect('admin_side:add_rooms')

    return render(request, 'add_rooms.html', {'courses': courses})



@role_required(['admin'])
def view_rooms(request):
    rooms = Room.objects.all()
    return render(request, 'view_rooms.html', {'rooms': rooms})



def delete_course(request, course_id):
    # Get the specific course object, or return a 404 error if not found
    course = get_object_or_404(Course, pk=course_id)
    
    if request.method == 'POST':
        # --- THIS IS THE FIX ---
        # Change course.name to course.course_name
        course_name = course.course_name 
        
        course.delete()
        
        # You can now use course_name in your success message
        messages.success(request, f"Course '{course_name}' has been deleted successfully.")
        
        return redirect('admin_side:view_courses')
        
    # If it's not a POST request, just redirect back
    return redirect('admin_side:manage_courses')


# ----------------------Section page views------------------
@role_required(['admin'])
def add_section(request):
    if request.method == 'POST':
        form = SectionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Section added successfully.")
            return redirect('admin_side:view_sections')
    else:
        form = SectionForm()
    context = {'form': form}
    return render(request, 'add_section.html', context)


@role_required(['admin'])
def section_list(request):
    all_sections = Section.objects.all()
    context = {'sections': all_sections}
    return render(request, 'section_list.html', context)




@role_required(['admin'])
def import_sections(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        decoded_file = file.read().decode('utf-8').splitlines()
        reader = csv.DictReader(decoded_file)

        added = 0
        skipped = 0

        for row in reader:
            try:
                # 1. fetch department
                dept = Department.objects.get(name=row['department_name'].strip())

                # 2. fetch semester (unique per dept + sem_number)
                sem = Semester.objects.get(
                    department=dept,
                    sem_number=int(row['semester'])
                )

                # 3. create section
                Section.objects.create(
                    section_id=row['section_id'].strip(),
                    department_name=dept,
                    semester=sem,
                    section_number=row['section_number'].strip(),
                    section_capacity=int(row['section_capacity'])
                )

                added += 1

            except Exception as e:
                print("ERROR:", e)
                skipped += 1

        messages.success(request, f"✅ {added} sections imported — ⚠ {skipped} skipped.")
        return redirect('admin_side:add_section')

    return render(request, 'import_sections.html')

@role_required(['admin'])
def view_timetable(request):
    # Fetch timetable entries; order isn't strictly necessary but useful for debug
    entries = TimetableEntry.objects.all().order_by("section", "day", "start_slot")

    # Debug print (optional)
    # print("\n=== ENTRIES IN DB ===")
    # for e in entries:
    #     print(e.section, e.course, e.day, e.start_slot)

    # Build canonical slot labels from Meeting definitions (preserve order)
    meetings = list(Meeting.objects.order_by("day", "slot_start"))
    slot_labels = []
    seen_labels = []
    if meetings:
        slots_by_day = {}
        for m in meetings:
            slots_by_day.setdefault(m.day, []).append((m.slot_start, m.slot_end))

        # Determine max slots per day and build consistent labels
        max_slots = max(len(v) for v in slots_by_day.values()) if slots_by_day else 0
        for i in range(max_slots):
            # pick first day's i-th to build label, fallback if missing
            for d, slots in slots_by_day.items():
                if i < len(slots):
                    start, end = slots[i]
                    label = f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}"
                    if label not in seen_labels:
                        seen_labels.append(label)
                    break
    else:
        # fallback fixed labels if no meetings defined
        default_slots = [("09:00","10:00"),("10:00","11:00"),("11:00","12:00"),("13:00","14:00"),("14:00","15:00"),("15:00","16:00")]
        for s,e in default_slots:
            seen_labels.append(f"{s}–{e}")

    slot_labels = seen_labels

    days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"]

    # Build timetable dict: section -> time_label -> day -> entry
    timetable = {}
    for e in entries:
        # make sure indices are valid
        start_idx = e.start_slot if isinstance(e.start_slot, int) else 0
        # clamp start_idx into available slot_labels range
        if start_idx < 0:
            start_idx = 0
        if start_idx >= len(slot_labels):
            # skip entries that point outside the defined slots (log for debugging)
            # print("WARN: skipping entry with out-of-range start_slot", e, start_idx)
            continue

        time_label = slot_labels[start_idx]
        sec_key = str(e.section)
        timetable.setdefault(sec_key, {})
        timetable[sec_key].setdefault(time_label, {})
        # store a simple dict with the fields needed by template
        timetable[sec_key][time_label][e.day] = {
            "course": getattr(e.course, "course_name", str(e.course)),
            "room": getattr(e.room, "room_id", str(e.room)) if e.room else None,
            "teacher": getattr(e.teacher, "name", str(e.teacher)) if e.teacher else None,
            "duration": e.duration if e.duration is not None else 1
        }

    return render(request, "view_timetable.html", {
        "sections": timetable,
        "days": days,
        "slot_labels": slot_labels,
    })

@role_required(['admin'])
def generate_timetable(request):

    if request.method == "POST":

        # store solver output in temporary diagnostics file (optional)
        tmp = tempfile.gettempdir()
        result_path = os.path.join(tmp, f"tt_result_{request.user.id}.json")

        try:
            # 🚀 START SOLVER IN BACKGROUND (non-blocking)
            pid = solver.run_in_background(
                max_time_seconds=60,
                top_n=8,
                use_ml=True,
                debug=False,
                result_path=result_path
            )

            messages.success(
                request, 
                f"🧠 Timetable generation started in background (PID = {pid}). "
                f"Refresh 'View Timetable' in a few seconds."
            )
        
        except Exception as e:
            messages.error(request, f"❌ Failed to start solver: {e}")
            return redirect("admin_side:generate_timetable")

        return redirect("admin_side:generate_timetable")

    return render(request, "generate_timetable.html")


@role_required(['admin'])
def import_rooms(request):
    """
    Expected CSV headers (case-insensitive): Room ID, Category, Capacity, Courses (optional)
    Example row:
    R101,Theory,50,
    R102,Lab,40,R102
    """
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]

        if not csv_file.name.lower().endswith(".csv"):
            messages.error(request, "File must be a CSV.")
            return redirect("admin_side:add_rooms")

        decoded_lines = csv_file.read().decode("utf-8-sig").splitlines()
        reader = csv.DictReader(decoded_lines)

        added = 0
        skipped = 0

        for i, row in enumerate(reader, start=1):
            try:
                # Accept multiple header variants
                room_id = (row.get("Room ID") or row.get("room_id") or row.get("room") or "").strip()
                category = (row.get("Category") or row.get("category") or "").strip()
                capacity_raw = (row.get("Capacity") or row.get("capacity") or "").strip()
                courses_str = row.get("Courses") or row.get("courses") or ""

                if not room_id or not category or not capacity_raw:
                    print(f"[IMPORT ROOMS] SKIP row {i} -> missing required: {row}")
                    skipped += 1
                    continue

                # Normalize category: model choices are 'Theory' and 'Lab'
                category_norm = category.capitalize()
                if category_norm not in ["Theory", "Lab"]:
                    print(f"[IMPORT ROOMS] SKIP row {i} -> invalid category '{category}': {row}")
                    skipped += 1
                    continue

                try:
                    capacity = int(capacity_raw)
                except ValueError:
                    print(f"[IMPORT ROOMS] SKIP row {i} -> invalid capacity '{capacity_raw}': {row}")
                    skipped += 1
                    continue

                # Create or update room (don't overwrite category/capacity if updating unintentionally)
                room, created = Room.objects.get_or_create(
                    room_id=room_id,
                    defaults={"category": category_norm, "capacity": capacity}
                )

                if not created:
                    # Update category/capacity if different
                    changed = False
                    if room.category != category_norm:
                        room.category = category_norm
                        changed = True
                    if room.capacity != capacity:
                        room.capacity = capacity
                        changed = True
                    if changed:
                        room.save()

                # Set M2M courses only if category == Lab (optional)
                if courses_str:
                    course_ids = [c.strip() for c in courses_str.split(",") if c.strip()]
                    matching_courses = Course.objects.filter(courseid__in=course_ids)
                    # If theory room, we must not assign courses (model.clean prevents it)
                    if room.category == "Theory" and matching_courses.exists():
                        print(f"[IMPORT ROOMS] SKIP assigning courses to Theory room {room_id} (row {i})")
                        # do not assign courses
                    else:
                        room.courses.set(matching_courses)

                added += 1

            except Exception as e:
                # log detailed info to console
                print(f"[IMPORT ROOMS] ERROR row {i}: {e} | ROW: {row}")
                skipped += 1

        messages.success(request, f"Rooms imported: {added} — Skipped: {skipped}")
        return redirect("admin_side:add_rooms")

    # GET
    return render(request, "import_rooms.html")