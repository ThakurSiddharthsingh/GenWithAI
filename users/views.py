from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.views.decorators.csrf import csrf_protect 
from django.middleware.csrf import get_token

def homepage(request):
    return render(request, 'homepage.html')

@csrf_protect
def login_view(request):
    

    get_token(request)


    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)

            # Redirect based on role with namespace
            if user.role == 'admin':
                return redirect('admin_side:admin_dashboard')
            elif user.role == 'faculty':
                return redirect('faculty_side:faculty_dashboard')
            elif user.role == 'student':
                return redirect('student_side:student_dashboard')  # fixed
        else:
            messages.error(request, 'Invalid username or password')
            
    return render(request, 'login.html')


def logout_view(request):
    if request.method == 'POST':  # Only allow POST for logout
        logout(request)           # Ends the user session
        return redirect('homepage')  # Redirect to homepage
    return redirect('homepage')  