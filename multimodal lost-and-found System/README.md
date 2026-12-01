# Campus Found

A complete **Campus Lost and Found Management System** for students, staff, and administrators.

Tagline: *Lost something? Let’s bring it home.*

## Features

- Student/staff registration, login, profile, and password change
- Report lost and found items with image uploads
- Searchable found-item directory with filters and pagination
- Claim workflow with administrator review
- Rule-based possible-match suggestions
- In-app notifications
- Separate administrator desk for reports, claims, users, categories, locations, and analytics
- CSV export of report data

## Setup

Use Python 3.11+ in the project folder:

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

## Demo accounts

Created by `python manage.py seed_demo`:

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@campus.edu` | `AdminPass123` |
| Student | `aisha@campus.edu` | `StudentPass123` |
| Student | `rohan@campus.edu` | `StudentPass123` |
| Student | `priya@campus.edu` | `StudentPass123` |

## Create your own administrator

```powershell
python manage.py createsuperuser
```

Use a college email, full name, and student/staff ID. Superusers are stored with the administrator role.

You can also keep using the seeded `admin@campus.edu` account.

## Tests

```powershell
python manage.py test
```

## Notes

- Public listings hide private identifying details and contact information.
- Matching is rule-based (category, title, color, brand, location, dates) and labeled as a *possible* match only.
- Email delivery is not required. Notifications are stored in the database.
- Media uploads are stored locally in `media/`.
