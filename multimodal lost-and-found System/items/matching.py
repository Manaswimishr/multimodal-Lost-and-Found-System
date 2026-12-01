import logging
import sys
import threading

from django.db.models import Q

from .models import ItemReport, MatchSuggestion

logger = logging.getLogger(__name__)


def _tokens(text):
    if not text:
        return set()
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    stop = {"the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for", "with", "my", "lost", "found"}
    return {word for word in cleaned.split() if len(word) > 2 and word not in stop}


def score_match(lost, found):
    score = 0
    reasons = []

    if lost.category_id and lost.category_id == found.category_id:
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

    if lost.location_id and lost.location_id == found.location_id:
        score += 15
        reasons.append("Same campus location")

    if lost.incident_date and found.incident_date:
        delta = abs((found.incident_date - lost.incident_date).days)
        if delta <= 2:
            score += 12
            reasons.append("Dates are very close")
        elif delta <= 7:
            score += 6
            reasons.append("Dates are within a week")

    return score, reasons


def clip_similarity(left, right):
    if not left.embedding or not right.embedding:
        return None
    try:
        from .embeddings import cosine_similarity

        return cosine_similarity(left.embedding, right.embedding)
    except Exception:
        logger.exception("Could not compare embeddings.")
        return None


def combined_score(rule_score, similarity):
    clip_points = 0.0
    if similarity is not None:
        clip_points = max(0.0, float(similarity)) * 60
    return rule_score + clip_points


def fallback_probability(rule_score, similarity):
    """Used only when Gemini does not return a probability."""
    rule_part = min(max(rule_score, 0), 100) * 0.7
    clip = 0.0 if similarity is None else max(0.0, min(float(similarity), 1.0))
    return int(round(min(100, rule_part + clip * 30)))


def find_matches_for(report, limit=6, min_score=40):
    if report.item_type == ItemReport.ItemType.LOST:
        candidates = ItemReport.objects.filter(
            item_type=ItemReport.ItemType.FOUND,
            status=ItemReport.Status.AVAILABLE,
        )
    else:
        candidates = ItemReport.objects.filter(
            item_type=ItemReport.ItemType.LOST,
            status=ItemReport.Status.ACTIVE,
        )
    candidates = candidates.exclude(reporter=report.reporter).exclude(pk=report.pk)
    candidates = candidates.select_related("category", "location", "reporter")

    scored = []
    for other in candidates:
        lost, found = (report, other) if report.is_lost else (other, report)
        score, reasons = score_match(lost, found)
        similarity = clip_similarity(lost, found)
        total = combined_score(score, similarity)
        if total >= min_score and total > 0:
            scored.append(
                {
                    "report": other,
                    "score": score,
                    "reasons": reasons,
                    "clip_similarity": similarity,
                    "combined_score": total,
                }
            )

    scored.sort(key=lambda item: item["combined_score"], reverse=True)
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
    results.sort(key=lambda item: item["combined_score"], reverse=True)
    return results[:limit]


def _pair(report, other):
    if report.is_lost:
        return report, other
    return other, report


def _fresh(suggestion, lost, found):
    return (
        suggestion is not None
        and suggestion.lost_updated_at == lost.updated_at
        and suggestion.found_updated_at == found.updated_at
        and suggestion.ai_probability is not None
    )


def enrich_report_matches(report_id):
    from .ai import compare_items

    report = ItemReport.objects.filter(pk=report_id).first()
    if report is None or not report.is_open:
        return
    matches = find_matches_for(report, limit=3, min_score=0)
    for match in matches:
        other = match["report"]
        lost, found = _pair(report, other)
        suggestion = MatchSuggestion.objects.filter(lost_report=lost, found_report=found).first()
        if _fresh(suggestion, lost, found):
            continue
        ai_result = compare_items(lost, found)
        if ai_result and ai_result.get("match_probability") is not None:
            probability = ai_result["match_probability"]
            reasons = ai_result.get("reasons") or match["reasons"]
        else:
            probability = fallback_probability(match["score"], match["clip_similarity"])
            reasons = list(match["reasons"])
            reasons.append("Estimated from the report details and visual similarity because Gemini was unavailable.")
        MatchSuggestion.objects.update_or_create(
            lost_report=lost,
            found_report=found,
            defaults={
                "rule_score": match["score"],
                "clip_similarity": match["clip_similarity"],
                "ai_probability": probability,
                "reasons": reasons,
                "lost_updated_at": lost.updated_at,
                "found_updated_at": found.updated_at,
            },
        )


def schedule_match_enrichment(report_id):
    if "test" in sys.argv:
        try:
            enrich_report_matches(report_id)
        except Exception:
            logger.exception("Match enrichment failed.")
        return

    def runner():
        from django.db import close_old_connections

        close_old_connections()
        try:
            enrich_report_matches(report_id)
        except Exception:
            logger.exception("Match enrichment failed.")
        finally:
            close_old_connections()

    threading.Thread(target=runner, daemon=True).start()


def admin_match_rows(report):
    rows = []
    for match in find_matches_for(report, limit=3, min_score=0):
        other = match["report"]
        lost, found = _pair(report, other)
        suggestion = MatchSuggestion.objects.filter(lost_report=lost, found_report=found).first()
        if _fresh(suggestion, lost, found):
            probability = suggestion.ai_probability
            reasons = suggestion.reasons or []
        else:
            probability = fallback_probability(match["score"], match["clip_similarity"])
            reasons = match["reasons"]
        rows.append(
            {
                "report": other,
                "probability": probability,
                "reasons": reasons,
            }
        )
    return rows


def search_similar_found(vector, limit=5):
    if not vector:
        return []
    from .embeddings import cosine_similarity

    found_items = (
        ItemReport.objects.filter(item_type=ItemReport.ItemType.FOUND)
        .exclude(status=ItemReport.Status.WITHDRAWN)
        .exclude(embedding__isnull=True)
        .select_related("category", "location")
    )
    scored = []
    for item in found_items:
        try:
            similarity = cosine_similarity(vector, item.embedding)
        except Exception:
            logger.exception("Could not score a found item.")
            continue
        scored.append((similarity, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for similarity, item in scored[:limit] if similarity > 0]
