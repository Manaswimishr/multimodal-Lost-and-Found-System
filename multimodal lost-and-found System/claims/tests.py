from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from claims.models import Claim
from items.models import Category, ItemReport, Location
from notifications.models import Notification


class ClaimTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Keys")
        self.location = Location.objects.create(name="Cafeteria")
        self.admin = User.objects.create_superuser(
            email="admin@campus.edu",
            password="AdminPass123",
            full_name="Admin",
            student_id="ADM-2",
            department="Affairs",
        )
        self.finder = User.objects.create_user(
            email="finder@campus.edu",
            password="StudentPass123",
            full_name="Finder",
            student_id="STU-20",
            department="CS",
        )
        self.owner = User.objects.create_user(
            email="owner@campus.edu",
            password="StudentPass123",
            full_name="Owner",
            student_id="STU-21",
            department="CS",
        )
        self.item = ItemReport.objects.create(
            reporter=self.finder,
            title="Silver keys",
            item_type=ItemReport.ItemType.FOUND,
            category=self.category,
            description="A set of keys",
            incident_date=date.today(),
            location=self.location,
            identifying_details="leaf charm",
            status=ItemReport.Status.AVAILABLE,
        )

    def test_claim_submission_and_duplicate_prevention(self):
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        payload = {
            "reason": "These are my keys.",
            "private_evidence": "There is a wooden leaf charm.",
            "additional_info": "",
        }
        first = self.client.post(reverse("claims:create", args=[self.item.pk]), payload)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(Claim.objects.filter(claimant=self.owner, found_item=self.item).count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.finder).exists())
        second = self.client.post(reverse("claims:create", args=[self.item.pk]), payload)
        self.assertEqual(second.status_code, 302)
        self.assertEqual(Claim.objects.filter(claimant=self.owner, found_item=self.item).count(), 1)

    def test_claim_approval_updates_status_and_notifies(self):
        claim = Claim.objects.create(
            claimant=self.owner,
            found_item=self.item,
            reason="Mine",
            private_evidence="leaf charm",
        )
        self.client.login(email="admin@campus.edu", password="AdminPass123")
        response = self.client.post(
            reverse("dashboard:admin_claim_detail", args=[claim.pk]),
            {"decision": "approved", "admin_note": "Details match."},
        )
        self.assertEqual(response.status_code, 302)
        claim.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.APPROVED)
        self.assertEqual(self.item.status, ItemReport.Status.CLAIMED)
        self.assertTrue(Notification.objects.filter(recipient=self.owner, title="Claim approved").exists())

    def test_claim_rejection(self):
        claim = Claim.objects.create(
            claimant=self.owner,
            found_item=self.item,
            reason="Mine",
            private_evidence="leaf charm",
        )
        self.client.login(email="admin@campus.edu", password="AdminPass123")
        self.client.post(
            reverse("dashboard:admin_claim_detail", args=[claim.pk]),
            {"decision": "rejected", "admin_note": "Does not match."},
        )
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.REJECTED)
        self.assertTrue(Notification.objects.filter(recipient=self.owner, title="Claim not approved").exists())

    def test_student_cannot_approve_claim(self):
        claim = Claim.objects.create(
            claimant=self.owner,
            found_item=self.item,
            reason="Mine",
            private_evidence="leaf charm",
        )
        self.client.login(email="owner@campus.edu", password="StudentPass123")
        response = self.client.post(
            reverse("dashboard:admin_claim_detail", args=[claim.pk]),
            {"decision": "approved", "admin_note": "nope"},
        )
        self.assertEqual(response.status_code, 403)
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.PENDING)
