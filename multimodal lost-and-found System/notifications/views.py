from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import ListView

from core.mixins import ActiveAccountMixin

from .models import Notification


class NotificationListView(ActiveAccountMixin, ListView):
    template_name = "notifications/list.html"
    context_object_name = "notifications"
    paginate_by = 15

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class MarkNotificationReadView(ActiveAccountMixin, View):
    def post(self, request, pk):
        note = get_object_or_404(Notification, pk=pk, recipient=request.user)
        note.is_read = True
        note.save(update_fields=["is_read"])
        return redirect(note.get_target_url())


class MarkAllReadView(ActiveAccountMixin, View):
    def post(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return redirect("notifications:list")
