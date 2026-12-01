from django.conf import settings
from django.core.exceptions import ValidationError


def validate_image_upload(file):
    if not file:
        return
    if file.size > settings.MAX_UPLOAD_SIZE:
        raise ValidationError("Please upload an image smaller than 5 MB.")
    content_type = getattr(file, "content_type", "")
    if content_type and content_type not in settings.ALLOWED_IMAGE_TYPES:
        raise ValidationError("Only JPEG, PNG, and WEBP images are allowed.")
