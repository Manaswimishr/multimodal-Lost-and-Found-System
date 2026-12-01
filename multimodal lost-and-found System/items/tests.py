from datetime import date
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from items.matching import enrich_report_matches, find_matches_for
from items.models import Category, ItemReport, Location, MatchSuggestion


@override_settings(GEMINI_API_KEY="")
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

    def test_empty_report_is_rejected(self):
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        response = self.client.post(reverse("items:report_create", args=["lost"]), {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Provide at least an image, a title, or a description.")
        self.assertEqual(ItemReport.objects.count(), 0)

    def test_description_only_report_is_saved(self):
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        response = self.client.post(
            reverse("items:report_create", args=["found"]),
            {"description": "A red umbrella near the entrance."},
        )
        self.assertEqual(response.status_code, 302)
        report = ItemReport.objects.get()
        self.assertIsNone(report.title)
        self.assertIsNone(report.category_id)
        self.assertIsNone(report.location_id)
        self.assertIsNone(report.incident_date)
        page = self.client.get(report.get_absolute_url())
        self.assertContains(page, "Untitled item")
        self.assertContains(page, "Uncategorized")
        self.assertContains(page, "Location not specified")
        self.assertContains(page, "Date unknown")

    @patch("items.ai.extract_attributes")
    def test_image_only_report_gets_a_generated_title(self, extract):
        extract.return_value = {
            "title": None,
            "category": "Electronics",
            "color": "black",
            "brand": None,
            "material": None,
            "visible_text": None,
            "distinguishing_marks": None,
            "short_description": "Black charger",
        }
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        buffer = BytesIO()
        Image.new("RGB", (8, 8), "black").save(buffer, format="JPEG")
        image = SimpleUploadedFile("charger.jpg", buffer.getvalue(), content_type="image/jpeg")
        response = self.client.post(reverse("items:report_create", args=["found"]), {"image": image})
        self.assertEqual(response.status_code, 302)
        report = ItemReport.objects.get()
        self.assertTrue(report.title)
        self.assertEqual(report.category, self.category)
        self.assertEqual(report.description, "Black charger")

    def test_null_fields_can_still_match(self):
        lost = ItemReport.objects.create(
            reporter=self.owner,
            title="Blue water bottle",
            item_type=ItemReport.ItemType.LOST,
            description="Blue bottle",
            status=ItemReport.Status.ACTIVE,
        )
        found = ItemReport.objects.create(
            reporter=self.other,
            title="Blue water bottle",
            item_type=ItemReport.ItemType.FOUND,
            description="Blue bottle",
            status=ItemReport.Status.AVAILABLE,
        )
        matches = find_matches_for(lost, min_score=1)
        self.assertEqual(matches[0]["report"].pk, found.pk)

    @patch("items.ai.compare_items", return_value=None)
    def test_match_falls_back_when_gemini_fails(self, _compare):
        lost = ItemReport.objects.create(
            reporter=self.owner,
            title="Grey laptop",
            item_type=ItemReport.ItemType.LOST,
            category=self.category,
            status=ItemReport.Status.ACTIVE,
        )
        ItemReport.objects.create(
            reporter=self.other,
            title="Grey laptop",
            item_type=ItemReport.ItemType.FOUND,
            category=self.category,
            status=ItemReport.Status.AVAILABLE,
        )
        enrich_report_matches(lost.pk)
        suggestion = MatchSuggestion.objects.get()
        self.assertIsNotNone(suggestion.ai_probability)
        self.assertTrue(any("unavailable" in reason.lower() for reason in suggestion.reasons))

    @patch("items.ai.compare_items", return_value={"match_probability": 80, "reasons": ["Same shell"]})
    def test_match_suggestion_is_cached_until_a_report_changes(self, compare):
        lost = ItemReport.objects.create(
            reporter=self.owner,
            title="Grey laptop",
            item_type=ItemReport.ItemType.LOST,
            category=self.category,
            status=ItemReport.Status.ACTIVE,
        )
        ItemReport.objects.create(
            reporter=self.other,
            title="Grey laptop",
            item_type=ItemReport.ItemType.FOUND,
            category=self.category,
            status=ItemReport.Status.AVAILABLE,
        )
        enrich_report_matches(lost.pk)
        enrich_report_matches(lost.pk)
        self.assertEqual(compare.call_count, 1)
        lost.description = "Updated sticker on the lid"
        lost.save()
        enrich_report_matches(lost.pk)
        self.assertEqual(compare.call_count, 2)

    def test_students_do_not_see_ai_percentages(self):
        lost = ItemReport.objects.create(
            reporter=self.owner,
            title="Lost phone",
            item_type=ItemReport.ItemType.LOST,
            category=self.category,
            description="Phone",
            status=ItemReport.Status.ACTIVE,
            identifying_details="SERIAL-SECRET-42",
            ai_attributes={"visible_text": "SECRET-MARK-99"},
        )
        found = ItemReport.objects.create(
            reporter=self.other,
            title="Found phone",
            item_type=ItemReport.ItemType.FOUND,
            category=self.category,
            description="Phone",
            status=ItemReport.Status.AVAILABLE,
        )
        MatchSuggestion.objects.create(
            lost_report=lost,
            found_report=found,
            rule_score=40,
            ai_probability=91,
            reasons=["Same shell color"],
            lost_updated_at=lost.updated_at,
            found_updated_at=found.updated_at,
        )
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        page = self.client.get(lost.get_absolute_url())
        self.assertNotContains(page, "91%")
        self.assertNotContains(page, "advisory only")
        self.assertNotContains(page, "SECRET-MARK-99")
        self.client.logout()
        admin = User.objects.create_superuser(
            email="admin@campus.edu",
            password="AdminPass123",
            full_name="Admin",
            student_id="ADM-9",
            department="Affairs",
        )
        self.client.login(email=admin.email, password="AdminPass123")
        admin_page = self.client.get(reverse("dashboard:admin_report_detail", args=[lost.pk]))
        self.assertContains(admin_page, "91%")
        self.assertContains(admin_page, "AI estimate, advisory only")

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-3.8-flash")
    @patch("items.ai._image_part", return_value=object())
    @patch("items.ai._call_model", side_effect=TimeoutError("timed out"))
    def test_extract_returns_none_when_gemini_fails(self, _call, _part):
        from items.ai import extract_attributes

        image = SimpleUploadedFile("item.jpg", b"fake-image", content_type="image/jpeg")
        self.assertIsNone(extract_attributes(image))
