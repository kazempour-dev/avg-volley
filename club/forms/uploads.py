"""Validation shared by every upload field.

Files are judged by their content; the browser's content type is ignored.
"""
from io import BytesIO
from uuid import uuid4

from django import forms
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps

IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
IMAGE_LIMIT = 5 * 1024 * 1024
MEDIA_LIMIT = 10 * 1024 * 1024
MAX_EDGE = 1600


def clean_image(upload):
    """Re-encode a new image as WebP; leave an unchanged stored file alone.

    Re-encoding fixes phone rotation, limits dimensions and removes metadata
    such as the GPS position where a player's photo was taken.
    """
    if not isinstance(upload, UploadedFile):
        return upload
    if upload.size > IMAGE_LIMIT:
        raise forms.ValidationError(_("Choose an image smaller than 5 MB."))
    try:
        upload.seek(0)
        with Image.open(upload, formats=IMAGE_FORMATS) as source:
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise forms.ValidationError(_("Choose a JPG, PNG or WebP image.")) from error
    image.thumbnail((MAX_EDGE, MAX_EDGE))
    stream = BytesIO()
    image.save(stream, "WEBP", quality=84)
    return ContentFile(stream.getvalue(), name=f"{uuid4().hex}.webp")


def clean_media(upload):
    """Accept an image or a real MP4 file."""
    if not isinstance(upload, UploadedFile):
        return upload
    if upload.name.lower().endswith(".mp4"):
        if upload.size > MEDIA_LIMIT:
            raise forms.ValidationError(_("Choose a file smaller than 10 MB."))
        upload.seek(0)
        header = upload.read(12)
        upload.seek(0)
        if header[4:8] != b"ftyp":
            raise forms.ValidationError(_("This file is not a valid MP4 video."))
        return upload
    return clean_image(upload)
