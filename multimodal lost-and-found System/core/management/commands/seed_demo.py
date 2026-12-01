from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from claims.models import Claim
from items.models import Category, ItemReport, Location
from notifications.services import notify


class Command(BaseCommand):
    help = "Load demo categories, locations, users, and sample reports."

    def handle(self, *args, **options):
        categories = [
            ("Electronics", "Phones, earphones, laptops, chargers"),
            ("ID Cards", "Student IDs, staff badges, library cards"),
            ("Books and Stationery", "Notebooks, textbooks, pens"),
            ("Bags", "Backpacks, totes, laptop bags"),
            ("Wallets", "Wallets, purses, card holders"),
            ("Keys", "Room keys, vehicle keys, keychains"),
            ("Clothing", "Jackets, scarves, uniforms"),
            ("Accessories", "Glasses, jewellery, umbrellas"),
            ("Other", "Anything that does not fit above"),
        ]
        for name, description in categories:
            Category.objects.get_or_create(name=name, defaults={"description": description})

        locations = [
            ("Main Library", "Central campus library"),
            ("Science Block", "Labs and lecture halls"),
            ("Cafeteria", "Main dining hall"),
            ("Sports Complex", "Indoor courts and grounds"),
            ("Hostel A", "Undergraduate residence"),
            ("Admin Building", "Registrar and offices"),
            ("Lecture Hall 2", "Large lecture theatre"),
            ("Parking Lot B", "West parking area"),
        ]
        for name, description in locations:
            Location.objects.get_or_create(name=name, defaults={"description": description})

        admin, created = User.objects.get_or_create(
            email="admin@campus.edu",
            defaults={
                "full_name": "Campus Administrator",
                "student_id": "ADM-0001",
                "department": "Student Affairs",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin.set_password("AdminPass123")
            admin.save()

        students = [
            ("Aisha Rahman", "aisha@campus.edu", "STU-1001", "Computer Science"),
            ("Rohan Mehta", "rohan@campus.edu", "STU-1002", "Mechanical Engineering"),
            ("Priya Nair", "priya@campus.edu", "STU-1003", "English"),
        ]
        users = []
        for full_name, email, student_id, department in students:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "student_id": student_id,
                    "department": department,
                    "phone": "9876543210",
                    "role": User.Role.STUDENT,
                },
            )
            if created:
                user.set_password("StudentPass123")
                user.save()
            users.append(user)

        electronics = Category.objects.get(name="Electronics")
        ids = Category.objects.get(name="ID Cards")
        bags = Category.objects.get(name="Bags")
        keys = Category.objects.get(name="Keys")
        library = Location.objects.get(name="Main Library")
        cafe = Location.objects.get(name="Cafeteria")
        science = Location.objects.get(name="Science Block")

        samples = [
            {
                "reporter": users[0],
                "title": "Black wireless earphones",
                "item_type": ItemReport.ItemType.LOST,
                "category": electronics,
                "description": "Small black bluetooth earphones in a matte charging case.",
                "incident_date": date.today() - timedelta(days=2),
                "location": library,
                "color": "Black",
                "brand": "SoundPeak",
                "identifying_details": "Tiny sticker of a blue star on the case lid.",
                "status": ItemReport.Status.ACTIVE,
            },
            {
                "reporter": users[1],
                "title": "Black bluetooth earphones case",
                "item_type": ItemReport.ItemType.FOUND,
                "category": electronics,
                "description": "Found a compact black earphone case near the reading tables.",
                "incident_date": date.today() - timedelta(days=1),
                "location": library,
                "color": "Black",
                "brand": "SoundPeak",
                "identifying_details": "Blue star sticker on the lid.",
                "status": ItemReport.Status.AVAILABLE,
            },
            {
                "reporter": users[2],
                "title": "College ID card",
                "item_type": ItemReport.ItemType.FOUND,
                "category": ids,
                "description": "A student identity card found near the tray return area.",
                "incident_date": date.today() - timedelta(days=1),
                "location": cafe,
                "color": "White",
                "brand": "",
                "identifying_details": "Name starts with P, lanyard is sage green.",
                "status": ItemReport.Status.AVAILABLE,
            },
            {
                "reporter": users[0],
                "title": "Canvas tote bag",
                "item_type": ItemReport.ItemType.FOUND,
                "category": bags,
                "description": "Beige canvas tote with lecture notes inside the front pocket.",
                "incident_date": date.today() - timedelta(days=3),
                "location": science,
                "color": "Beige",
                "brand": "",
                "identifying_details": "Hand-painted daisy on the side.",
                "status": ItemReport.Status.AVAILABLE,
            },
            {
                "reporter": users[2],
                "title": "Room keys on a wooden charm",
                "item_type": ItemReport.ItemType.LOST,
                "category": keys,
                "description": "Two keys and a wooden leaf charm, lost after lunch.",
                "incident_date": date.today() - timedelta(days=4),
                "location": cafe,
                "color": "Silver",
                "brand": "",
                "identifying_details": "Charm has the initials PN burned on the back.",
                "status": ItemReport.Status.ACTIVE,
            },
        ]

        created_reports = []
        for data in samples:
            report, _ = ItemReport.objects.get_or_create(
                reporter=data["reporter"],
                title=data["title"],
                item_type=data["item_type"],
                defaults=data,
            )
            created_reports.append(report)

        found_earphones = ItemReport.objects.filter(title="Black bluetooth earphones case").first()
        if found_earphones and not Claim.objects.filter(claimant=users[0], found_item=found_earphones).exists():
            claim = Claim.objects.create(
                claimant=users[0],
                found_item=found_earphones,
                reason="These look exactly like the earphones I lost in the library.",
                private_evidence="There is a tiny blue star sticker on the charging case lid.",
                status=Claim.Status.PENDING,
            )
            notify(
                found_earphones.reporter,
                "A claim was submitted",
                "Aisha submitted a claim for the black earphone case.",
                related_report=found_earphones,
                related_claim=claim,
            )

        self.stdout.write(self.style.SUCCESS("Demo data is ready."))
        self.stdout.write("Admin login: admin@campus.edu / AdminPass123")
        self.stdout.write("Student login: aisha@campus.edu / StudentPass123")
