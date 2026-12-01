from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView

from core.mixins import ActiveAccountMixin

from .forms import LoginForm, ProfileForm, RegisterForm, StyledPasswordChangeForm


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("dashboard:home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "Welcome to Multimodal Lost-and-Found System. Your account is ready.")
        return response


class CampusLoginView(LoginView):
    form_class = LoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        if self.request.user.is_campus_admin:
            return reverse_lazy("dashboard:admin_home")
        return reverse_lazy("dashboard:home")


class CampusLogoutView(LogoutView):
    next_page = reverse_lazy("core:home")


class ProfileView(ActiveAccountMixin, TemplateView):
    template_name = "accounts/profile.html"


class ProfileEditView(ActiveAccountMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile_edit.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Your profile has been updated.")
        return super().form_valid(form)


class PasswordChangePage(ActiveAccountMixin, TemplateView):
    template_name = "accounts/password_change.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = kwargs.get("form") or StyledPasswordChangeForm(self.request.user)
        return context

    def post(self, request, *args, **kwargs):
        form = StyledPasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been changed.")
            return redirect("accounts:profile")
        return render(request, self.template_name, {"form": form})
