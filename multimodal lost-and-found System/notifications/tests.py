from django.test import TestCase

from accounts.models import User
from notifications.models import Notification
from notifications.services import notify


class NotificationTests(TestCase):
    def test_notify_creates_unread_record(self):
        user = User.objects.create_user(
            email="note@campus.edu",
            password="StudentPass123",
            full_name="Note User",
            student_id="STU-30",
            department="CS",
        )
        notify(user, "Hello", "A message")
        note = Notification.objects.get(recipient=user)
        self.assertFalse(note.is_read)
        self.assertEqual(note.title, "Hello")
