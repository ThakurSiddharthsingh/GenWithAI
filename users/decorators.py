from django.http import HttpResponseForbidden

def role_required(allowed_roles=[]):
    """
    Decorator to restrict view access based on user role.
    Usage: @role_required(['admin'])
    """
    def decorator(view_func):
        def wrapper(request, *args, **kwargs):
            if request.user.is_authenticated and request.user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            return HttpResponseForbidden("You are not allowed to access this page")
        return wrapper
    return decorator
