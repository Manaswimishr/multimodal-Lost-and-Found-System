from django.test import TestCase
from django.urls import reverse

from .models import User


class AuthTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@campus.edu",
            password="AdminPass123",
            full_name="Admin User",
            student_id="ADM-1",
            department="Affairs",
        )
        self.student = User.objects.create_user(
            email="student@campus.edu",
            password="StudentPass123",
            full_name="Student User",
            student_id="STU-1",
            department="CS",
        )

    def test_registration(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "New Person",
                "email": "new@campus.edu",
                "student_id": "STU-9",
                "department": "Math",
                "phone": "",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email="new@campus.edu")
        self.assertEqual(user.role, User.Role.STUDENT)

    def test_login_logout(self):
        login = self.client.post(
            reverse("accounts:login"),
            {"username": "student@campus.edu", "password": "StudentPass123"},
        )
        self.assertEqual(login.status_code, 302)
        logout = self.client.post(reverse("accounts:logout"))
        self.assertEqual(logout.status_code, 302)

    def test_student_cannot_open_admin_dashboard(self):
        self.client.login(email="student@campus.edu", password="StudentPass123")
        response = self.client.get(reverse("dashboard:admin_home"))
        self.assertEqual(response.status_code, 403)

    def test_admin_can_open_admin_dashboard(self):
        self.client.login(email="admin@campus.edu", password="AdminPass123")
        response = self.client.get(reverse("dashboard:admin_home"))
        self.assertEqual(response.status_code, 200)
