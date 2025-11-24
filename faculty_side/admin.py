from django.shortcuts import render
from users.decorators import role_required

@role_required(['faculty'])
def faculty_dashboard(request):
    return render(request, 'faculty_side/dashboard.html')

