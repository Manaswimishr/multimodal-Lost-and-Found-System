from .models import Notification


def notify(recipient, title, message, related_report=None, related_claim=None):
    if recipient is None:
        return None
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        related_report=related_report,
        related_claim=related_claim,
    )
