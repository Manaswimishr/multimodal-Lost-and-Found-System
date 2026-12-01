from django.shortcuts import render

from items.models import ItemReport


def home(request):
    recent_found = (
        ItemReport.objects.filter(
            item_type=ItemReport.ItemType.FOUND,
            status__in=[ItemReport.Status.AVAILABLE, ItemReport.Status.CLAIMED, ItemReport.Status.RECOVERED],
        )
        .select_related("category", "location")
        .order_by("-created_at")[:6]
    )
    stats = {
        "reported": ItemReport.objects.count(),
        "recovered": ItemReport.objects.filter(status=ItemReport.Status.RECOVERED).count(),
        "active": ItemReport.objects.filter(
            status__in=[ItemReport.Status.ACTIVE, ItemReport.Status.AVAILABLE]
        ).count(),
    }
    return render(request, "core/home.html", {"recent_found": recent_found, "stats": stats})


def about(request):
    return render(request, "core/about.html")
