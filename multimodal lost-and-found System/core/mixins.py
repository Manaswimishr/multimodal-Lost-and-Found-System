from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


class ActiveAccountMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_account_active:
            from django.contrib.auth import logout

            logout(request)
            from django.contrib import messages

            messages.error(request, "Your account has been deactivated. Please contact campus support.")
            return redirect("accounts:login")
        return super().dispatch(request, *args, **kwargs)


class AdminRequiredMixin(ActiveAccountMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_campus_admin

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied("Administrators only.")
        return super().handle_no_permission()


def require_admin(user):
    if not user.is_authenticated or not user.is_campus_admin:
        raise PermissionDenied("Administrators only.")
