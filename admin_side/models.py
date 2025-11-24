from django.db import models
from datetime import datetime, timedelta
from django.core.exceptions import ValidationError

class Department(models.Model):
    dept_id = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.dept_id} - {self.name}"

class Semester(models.Model):
    sem_id = models.AutoField(primary_key=True)  # unique ID
    sem_number = models.PositiveIntegerField()   # e.g., 1,2,...8
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='semesters')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('sem_number', 'department')  # no duplicate semesters in the same dept
        ordering = ['department', 'sem_number']

    def __str__(self):
        return f"{self.department.name} - Semester {self.sem_number}"
    


class Course(models.Model):
    INSTRUCTION_CHOICES = [
        ('lab', 'Lab'),
        ('theory', 'Theory'),
        ('online', 'Online'),
    ]

    CURRICULUM_CHOICES = [
        ('major', 'Major'),
        ('minor', 'Minor'),
        ('elective', 'Elective'),
    ]

    courseid = models.CharField(max_length=20, unique=True)
    course_name = models.CharField(max_length=100)
    department = models.ForeignKey(Department, on_delete=models.CASCADE)
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE)
    credit = models.PositiveIntegerField()
    instruction_mode = models.CharField(max_length=10, choices=INSTRUCTION_CHOICES)
    curriculum_mode = models.CharField(max_length=10, choices=CURRICULUM_CHOICES)
    capacity = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.course_name} ({self.courseid})"
 
class Faculty(models.Model):
    faculty_id = models.CharField(max_length=10, unique=True)  # Custom ID like F001
    name = models.CharField(max_length=100, null=True, blank=True)  # Allow empty names for migration
    role = models.CharField(max_length=50)
    preference1 = models.ForeignKey(
        'Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='pref1_faculty'
    )
    preference2 = models.ForeignKey(
        'Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='pref2_faculty'
    )
    preference3 = models.ForeignKey(
        'Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='pref3_faculty'
    )

    def __str__(self):
        return f"{self.faculty_id} - {self.name or 'Unnamed'}"
    
    class Meta:
        db_table = 'Facultys'



class AcademicRequest(models.Model):
    """
    Represents an academic request from a student, which can be for an
    internship, training, or research.
    """

    # --- Choices for the request_type field ---
    INTERNSHIP = 'internship'
    TRAINING = 'training'
    RESEARCH = 'research'

    REQUEST_TYPE_CHOICES = [
        (INTERNSHIP, 'Internship'),
        (TRAINING, 'Training'),
        (RESEARCH, 'Research'),
    ]

    request_id = models.BigAutoField(primary_key=True)

    # --- Relations ---
    department = models.ForeignKey(
        "Department",  # assuming Department model exists
        on_delete=models.CASCADE,
        related_name="academic_requests"
    )
    semester = models.ForeignKey(
        "Semester",  # assuming Semester model exists
        on_delete=models.CASCADE,
        related_name="academic_requests"
    )

    request_type = models.CharField(
        max_length=20,
        choices=REQUEST_TYPE_CHOICES,
        default=INTERNSHIP
    )
    
    supervisor_required = models.BooleanField(default=False)
    faculty_supervisor_name = models.CharField(max_length=100, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        # Add custom validation logic
        if self.supervisor_required and not self.faculty_supervisor_name:
            raise ValidationError({
                'faculty_supervisor_name': 'You must provide a supervisor name if a supervisor is required.'
            })

        # Optional: clear the name if supervisor not required
        if not self.supervisor_required and self.faculty_supervisor_name:
            self.faculty_supervisor_name = ''

        def __str__(self):
            info = f"Request #{self.request_id} ({self.get_request_type_display()})"
            info += f" - Dept: {self.department.name} | Sem: {self.semester.sem_number}"
            if self.supervisor_required and self.faculty_supervisor_name:
                info += f" - Supervisor: {self.faculty_supervisor_name}"
            return info


    class Meta:
        verbose_name = "Academic Request"
        verbose_name_plural = "Academic Requests"
        ordering = ['-created_at']


# THIS IS THE CORRECTED CODE
class Section(models.Model):
    # Add a default value to the field
    section_id = models.CharField(max_length=100, unique=True, default='DEFAULT') 

    department_name = models.ForeignKey(
        "Department",
        on_delete=models.CASCADE,
        related_name="sections"
    )
    section_capacity = models.PositiveIntegerField(
        help_text='Maximum number of students in the section'
    )
    semester = models.ForeignKey(
        "Semester", 
        on_delete=models.CASCADE,
        related_name="sections"
    )
    section_number = models.CharField(
        max_length=10,
        help_text='The section identifier (e.g., A, B, 1, 2)'
    )

    class Meta:
        unique_together = [['department_name', 'semester', 'section_number']]
        ordering = ['department_name', 'semester', 'section_number']

    def __str__(self):
        return f'{self.section_id}: {self.department_name.name} - Sem {self.semester.sem_number} - Sec {self.section_number}'


class Meeting(models.Model):
    BLOCK_CHOICES = [
        ('core', 'Core'),
        ('elective', 'Elective'),
        ('break', 'Break'),
    ]

    DAY_CHOICES = [
        ('Monday', 'Monday'),
        ('Tuesday', 'Tuesday'),
        ('Wednesday', 'Wednesday'),
        ('Thursday', 'Thursday'),
        ('Friday', 'Friday'),
        ('Saturday', 'Saturday'),
        ('Sunday', 'Sunday'),
    ]

    meeting_id = models.CharField(max_length=20, primary_key=True)
    day = models.CharField(max_length=10, choices=DAY_CHOICES)  # <-- changed
    slot_start = models.TimeField()
    slot_end = models.TimeField()
    block_type = models.CharField(max_length=10, choices=BLOCK_CHOICES)

    class Meta:
        ordering = ['day', 'slot_start']

        

    def __str__(self):
        return f"{self.meeting_id} | {self.day} {self.slot_start.strftime('%H:%M')}-{self.slot_end.strftime('%H:%M')} | {self.block_type}"

    def clean(self):
        if self.slot_end <= self.slot_start:
            raise ValidationError("slot_end must be after slot_start")
        
        

class Room(models.Model):
    CATEGORY_THEORY = 'Theory'
    CATEGORY_LAB = 'Lab'
    CATEGORY_CHOICES = [
        (CATEGORY_THEORY, 'Theory'),
        (CATEGORY_LAB, 'Lab'),
    ]

    room_id = models.CharField(max_length=50, unique=True)
    capacity = models.PositiveIntegerField()
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    # only used when category == Lab; store course ids via M2M
    courses = models.ManyToManyField(Course, blank=True, related_name='rooms')

    def __str__(self):
        return f"{self.room_id} ({self.category})"

    def clean(self):
        # If updating an existing object, ensure theory rooms don't keep courses assigned
        if self.category == self.CATEGORY_THEORY and self.pk:
            if self.courses.exists():
                raise ValidationError("Theory rooms cannot have courses assigned.")


class TimetableEntry(models.Model):
    DAYS = [
        ('Monday', 'Monday'),
        ('Tuesday', 'Tuesday'),
        ('Wednesday', 'Wednesday'),
        ('Thursday', 'Thursday'),
        ('Friday', 'Friday'),
        ('Saturday', 'Saturday'),
    ]

    section = models.ForeignKey(Section, on_delete=models.CASCADE)
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    room = models.ForeignKey(Room, on_delete=models.CASCADE)
    teacher = models.ForeignKey(Faculty, on_delete=models.CASCADE)

    day = models.CharField(max_length=10, choices=DAYS)
    start_slot = models.PositiveIntegerField()
    duration = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.section.section_id} | {self.course.courseid} | {self.day} Slot {self.start_slot}"
