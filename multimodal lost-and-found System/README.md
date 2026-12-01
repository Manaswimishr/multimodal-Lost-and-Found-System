# Multimodal Lost-and-Found System

A complete lost and found system for students, staff, and administrators.

Tagline: *Lost something? Let’s bring it home.*

## Features

- Report a lost or found item with a photo, a name, or a description. Other report fields are optional.
- Gemini can suggest a title, category, color, brand, and description from a photo. Suggestions stay editable.
- CLIP similarity is added to the existing rule-based matcher.
- Gemini estimates a match percentage and short reasons for administrators only. It never approves, rejects, or closes anything.
- Claim checks get an advisory verification estimate for administrators only.
- Search found items with a photo or a description (top 5).
- Claim review, in-app notifications, admin desk, analytics, and CSV export.

## Setup

Use Python 3.11+ in the project folder:

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

### Environment

Copy `.env.example` to `.env`:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Google Gemini API key. Leave blank to skip AI calls. |
| `GEMINI_MODEL` | Model name. Defaults to `gemini-3.8-flash`. |

Do not commit `.env`. Reports still save if the key is missing, the model name is wrong, or Gemini is unavailable.

The first embedding can download `clip-ViT-B-32`. If that model cannot load, the report still saves.

For reports already in the database:

```powershell
python manage.py backfill_embeddings
```

`--ai-only` fills missing photo attributes. `--embeddings-only` fills missing embeddings.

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

## Tests

```powershell
python manage.py check
python manage.py test
```

## Notes

- AI output is advisory. Administrators make every final decision.
- Public pages and claimants do not see match percentages, private identifying details, or AI attributes.
- Do not upload ID cards, documents, faces, or phone numbers. Images may be sent to Gemini.
- Notifications are stored in the database. Email delivery is not required.
- Uploaded images are stored in `media/`.
