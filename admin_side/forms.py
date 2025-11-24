from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
from .models import Department, Semester, Course, Faculty, AcademicRequest
from .models import Section, Meeting, Room


User = get_user_model()

# ---------------------------
# USER FORM
# ---------------------------
class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(required=True, widget=forms.EmailInput(attrs={'class':'form-control'}))
    first_name = forms.CharField(required=False, widget=forms.TextInput(attrs={'class':'form-control'}))
    last_name = forms.CharField(required=False, widget=forms.TextInput(attrs={'class':'form-control'}))
    role = forms.ChoiceField(choices=User.ROLE_CHOICES, required=True, widget=forms.Select(attrs={'class':'form-control select-search'}))
    is_staff = forms.BooleanField(required=False, initial=True, label='Staff status')

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'role', 'is_staff', 'password1', 'password2')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data.get('first_name', '')
        user.last_name = self.cleaned_data.get('last_name', '')
        user.role = self.cleaned_data['role']
        user.is_staff = self.cleaned_data.get('is_staff', False)
        if commit:
            user.save()
        return user


# ---------------------------
# DEPARTMENT FORM
# ---------------------------
class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['dept_id', 'name']
        widgets = {
            'dept_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder':'Dept ID e.g. CSE'}),
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder':'Department Name'}),
        }


# ---------------------------
# SEMESTER FORM
# ---------------------------
class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = ['sem_number', 'department']
        widgets = {
            'sem_number': forms.NumberInput(attrs={'class':'form-control', 'min':1, 'max':12, 'placeholder':'Semester number'}),
            'department': forms.Select(attrs={'class':'form-control select-search'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['department'].queryset = Department.objects.all()


# ---------------------------
# COURSE FORM
# ---------------------------
class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = '__all__'
        labels = {
            'courseid': 'Course ID (e.g., CS101)',
            'course_name': 'Course Name',
            'department': 'Department',
            'semester': 'Semester',
            'credit': 'Credit Hours',
            'capacity': 'Max Capacity',
        }
        widgets = {
            'courseid': forms.TextInput(attrs={'class': 'form-control', 'placeholder':'Course ID'}),
            'course_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder':'Course Name'}),
            'department': forms.Select(attrs={'class': 'form-control select-search'}),
            'semester': forms.Select(attrs={'class': 'form-control select-search'}),
            'credit': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'instruction_mode': forms.Select(attrs={'class': 'form-control'}),
            'curriculum_mode': forms.Select(attrs={'class': 'form-control'}),
            'capacity': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['department'].queryset = Department.objects.all()
        # Assuming semester is between 1-8
        self.fields['semester'].queryset = Semester.objects.all()


# ---------------------------
# FACULTY FORM
# ---------------------------
class FacultyForm(forms.ModelForm):
    class Meta:
        model = Faculty
        fields = ['faculty_id', 'name', 'role', 'preference1', 'preference2', 'preference3']
        widgets = {
            'faculty_id': forms.TextInput(attrs={'class':'form-control', 'placeholder':'Faculty ID'}),
            'name': forms.TextInput(attrs={'class':'form-control', 'placeholder':'Faculty Name'}),
            'role': forms.Select(attrs={'class':'form-control select-search'}),
            'preference1': forms.Select(attrs={'class':'form-control select-search'}),
            'preference2': forms.Select(attrs={'class':'form-control select-search'}),
            'preference3': forms.Select(attrs={'class':'form-control select-search'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Populate preferences dynamically
        self.fields['preference1'].queryset = Course.objects.all()
        self.fields['preference2'].queryset = Course.objects.all()
        self.fields['preference3'].queryset = Course.objects.all()

    def save(self, commit=True):
        faculty = super().save(commit=False)
        # Convert empty preferences to None
        for pref in ['preference1', 'preference2', 'preference3']:
            if not getattr(faculty, pref):
                setattr(faculty, pref, None)
        if commit:
            faculty.save()
        return faculty


# ---------------------------
# ACADEMIC REQUEST FORM

class AcademicRequestForm(forms.ModelForm):
    class Meta:
        model = AcademicRequest
        fields = ['department', 'semester', 'request_type', 'supervisor_required', 'faculty_supervisor_name']
        labels = {
            'department': 'Department',
            'semester': 'Semester',
            'request_type': 'Type of Request',
            'supervisor_required': 'Supervisor Required?',
            'faculty_supervisor_name': "Supervisor",
        }
        widgets = {
            'department': forms.Select(attrs={'class': 'form-control select-search'}),
            'semester': forms.Select(attrs={'class': 'form-control select-search'}),
            'request_type': forms.Select(attrs={'class': 'form-control select-search'}),
            'supervisor_required': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'faculty_supervisor_name': forms.Select(attrs={'class': 'form-control select-search'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Populate department dropdown
        self.fields['department'].queryset = Department.objects.all()

        # Populate faculty dropdown
        self.fields['faculty_supervisor_name'].queryset = Faculty.objects.all()
        self.fields['faculty_supervisor_name'].required = False  # optional initially

        # Filter semesters based on selected department
        if 'department' in self.data:
            try:
                dept_id = int(self.data.get('department'))
                self.fields['semester'].queryset = Semester.objects.filter(department_id=dept_id)
            except (ValueError, TypeError):
                self.fields['semester'].queryset = Semester.objects.none()
        elif self.instance.pk:
            self.fields['semester'].queryset = Semester.objects.filter(department=self.instance.department)
        else:
            self.fields['semester'].queryset = Semester.objects.none()

    def clean(self):
        cleaned_data = super().clean()
        supervisor_required = cleaned_data.get("supervisor_required")
        faculty_supervisor = cleaned_data.get("faculty_supervisor_name")

        if supervisor_required and not faculty_supervisor:
            self.add_error('faculty_supervisor_name', 'Please select a supervisor if required.')
        if not supervisor_required:
            cleaned_data['faculty_supervisor_name'] = None
        return cleaned_data



# ------------Section form-------------------
class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ['section_id', 'department_name', 'semester', 'section_number', 'section_capacity']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Apply CSS classes and placeholders to all fields
        for field_name, field in self.fields.items():
            field.widget.attrs['class'] = 'form-control'
            field.widget.attrs['placeholder'] = f'Enter {field.label}'

class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ['meeting_id', 'day', 'slot_start', 'slot_end', 'block_type']
        widgets = {
            'day': forms.Select(attrs={'class':'form-select'}),
            'slot_start': forms.TimeInput(attrs={'type':'time', 'class':'form-input'}),
            'slot_end': forms.TimeInput(attrs={'type':'time', 'class':'form-input'}),
            'block_type': forms.Select(attrs={'class':'form-select'}),
        }


# ------rooms ----------

class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ['room_id', 'category', 'capacity', 'courses']
        labels = {
            'room_id': 'Room ID',
            'category': 'Room Type',
            'capacity': 'Capacity',
            'courses': 'Associated Courses (only for Lab)',
        }
        widgets = {
            'room_id': forms.TextInput(attrs={'class':'form-control', 'placeholder':'Room ID'}),
            'category': forms.Select(attrs={'class':'form-control select-search'}),
            'capacity': forms.NumberInput(attrs={'class':'form-control', 'min':1}),
            'courses': forms.SelectMultiple(attrs={'class':'form-control select-search'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only show courses for the same department? Optional
        self.fields['courses'].queryset = Course.objects.all()
        self.fields['courses'].required = False

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get('category')
        courses = cleaned_data.get('courses')

        if category == Room.CATEGORY_THEORY and courses:
            raise forms.ValidationError("Theory rooms cannot have courses assigned.")
        return cleaned_data


