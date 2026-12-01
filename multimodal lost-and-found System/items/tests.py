from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from items.models import Category, ItemReport, Location


class ItemReportTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Electronics")
        self.location = Location.objects.create(name="Library")
        self.owner = User.objects.create_user(
            email="owner@campus.edu",
            password="StudentPass123",
            full_name="Owner",
            student_id="STU-10",
            department="CS",
        )
        self.other = User.objects.create_user(
            email="other@campus.edu",
            password="StudentPass123",
            full_name="Other",
            student_id="STU-11",
            department="CS",
        )

    def _payload(self, title="Lost laptop"):
        return {
            "title": title,
            "category": self.category.pk,
            "description": "A grey laptop with a campus sticker.",
            "incident_date": date.today().isoformat(),
            "location": self.location.pk,
            "color": "Grey",
            "brand": "Aero",
            "identifying_details": "Scratch on the lid",
            "additional_notes": "",
        }

    def test_create_lost_report(self):
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        response = self.client.post(reverse("items:report_create", args=["lost"]), self._payload())
        self.assertEqual(response.status_code, 302)
        report = ItemReport.objects.get(title="Lost laptop")
        self.assertEqual(report.status, ItemReport.Status.ACTIVE)
        self.assertEqual(report.item_type, ItemReport.ItemType.LOST)

    def test_create_found_report(self):
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        response = self.client.post(
            reverse("items:report_create", args=["found"]),
            self._payload("Found laptop"),
        )
        self.assertEqual(response.status_code, 302)
        report = ItemReport.objects.get(title="Found laptop")
        self.assertEqual(report.status, ItemReport.Status.AVAILABLE)

    def test_user_cannot_edit_someone_elses_report(self):
        report = ItemReport.objects.create(
            reporter=self.owner,
            title="Owner bag",
            item_type=ItemReport.ItemType.LOST,
            category=self.category,
            description="Bag",
            incident_date=date.today(),
            location=self.location,
            identifying_details="patch",
            status=ItemReport.Status.ACTIVE,
        )
        self.client.login(email="other@campus.edu", password="StudentPass123")
        response = self.client.get(reverse("items:edit", args=[report.pk]))
        self.assertEqual(response.status_code, 404)
