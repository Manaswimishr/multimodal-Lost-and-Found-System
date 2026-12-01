from datetime import timedelta

from django.db.models import Q

from .models import ItemReport


def _tokens(text):
    if not text:
        return set()
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    stop = {"the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for", "with", "my", "lost", "found"}
    return {word for word in cleaned.split() if len(word) > 2 and word not in stop}


def score_match(lost, found):
    score = 0
    reasons = []

    if lost.category_id == found.category_id:
        score += 40
        reasons.append("Same category")

    title_overlap = _tokens(lost.title) & _tokens(found.title)
    if title_overlap:
        score += min(30, 10 * len(title_overlap))
        reasons.append("Similar title")

    desc_overlap = _tokens(lost.description) & _tokens(found.description)
    if desc_overlap:
        score += min(15, 5 * len(desc_overlap))
        reasons.append("Shared description details")

    if lost.color and found.color and lost.color.strip().lower() == found.color.strip().lower():
        score += 15
        reasons.append("Same color")

    if lost.brand and found.brand and lost.brand.strip().lower() == found.brand.strip().lower():
        score += 10
        reasons.append("Same brand")

    if lost.location_id == found.location_id:
        score += 15
        reasons.append("Same campus location")

    delta = abs((found.incident_date - lost.incident_date).days)
    if delta <= 2:
        score += 12
        reasons.append("Dates are very close")
    elif delta <= 7:
        score += 6
        reasons.append("Dates are within a week")

    return score, reasons


def find_matches_for(report, limit=6, min_score=40):
    if report.item_type == ItemReport.ItemType.LOST:
        candidates = ItemReport.objects.filter(
            item_type=ItemReport.ItemType.FOUND,
            status=ItemReport.Status.AVAILABLE,
        ).exclude(reporter=report.reporter)
        window_start = report.incident_date - timedelta(days=2)
        candidates = candidates.filter(incident_date__gte=window_start)
    else:
        candidates = ItemReport.objects.filter(
            item_type=ItemReport.ItemType.LOST,
            status=ItemReport.Status.ACTIVE,
        ).exclude(reporter=report.reporter)
        window_end = report.incident_date + timedelta(days=2)
        candidates = candidates.filter(incident_date__lte=window_end)

    candidates = candidates.select_related("category", "location", "reporter")

    if report.category_id:
        candidates = candidates.filter(
            Q(category=report.category) | Q(title__icontains=report.title.split()[0] if report.title else "")
        )

    scored = []
    for other in candidates:
        lost, found = (report, other) if report.is_lost else (other, report)
        score, reasons = score_match(lost, found)
        if score >= min_score:
            scored.append({"report": other, "score": score, "reasons": reasons})

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:limit]


def matches_for_user_lost_reports(user, limit=6):
    results = []
    lost_reports = ItemReport.objects.filter(
        reporter=user,
        item_type=ItemReport.ItemType.LOST,
        status=ItemReport.Status.ACTIVE,
    )
    for report in lost_reports:
        for match in find_matches_for(report, limit=3):
            results.append({"lost": report, **match})
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:limit]
