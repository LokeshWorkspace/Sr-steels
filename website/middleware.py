from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse


class AdminAuthMiddleware:
    """Protect all SR Steels admin portal pages (/manage/*) and admin APIs (/api/manage/*)."""

    EXEMPT_PATHS = {
        '/manage/login/',
        '/manage/logout/',
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or '/'
        is_manage_page = path.startswith('/manage/')
        is_manage_api = path.startswith('/api/manage/')

        if (is_manage_page or is_manage_api) and path not in self.EXEMPT_PATHS:
            user = getattr(request, 'user', None)
            if not (user and user.is_authenticated and user.is_staff):
                if is_manage_api:
                    return JsonResponse(
                        {'ok': False, 'error': 'Authentication required. Please sign in to SR Steels Admin.'},
                        status=401,
                    )
                login_url = reverse('admin_login')
                query = urlencode({'next': request.get_full_path()})
                return redirect(f'{login_url}?{query}')

        return self.get_response(request)
