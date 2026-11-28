"""Validation shared by staff entry points; all files stay in private storage."""
from pathlib import Path
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from accounts.profile_pictures import _png_dimensions, _jpeg_dimensions

IMAGE_LIMIT = 5 * 1024 * 1024
PDF_LIMIT = 10 * 1024 * 1024


def validate_image(upload):
    if upload.size > IMAGE_LIMIT:
        raise ValidationError("Images must be 5 MB or smaller.")
    data = upload.read(IMAGE_LIMIT + 1)
    upload.seek(0)
    ext = Path(upload.name).suffix.lower()
    valid = False
    if ext == '.png':
        dimensions = _png_dimensions(data)
        valid = dimensions and all(0 < n <= 8192 for n in dimensions)
    elif ext in ('.jpg', '.jpeg'):
        dimensions = _jpeg_dimensions(data)
        valid = dimensions and all(0 < n <= 8192 for n in dimensions)
    elif ext == '.webp':
        valid = (len(data) >= 30 and data[:4] == b'RIFF' and data[8:12] == b'WEBP'
                 and data[12:16] in (b'VP8 ', b'VP8L', b'VP8X')
                 and int.from_bytes(data[4:8], 'little') + 8 == len(data))
    if not valid or len(data) > IMAGE_LIMIT:
        raise ValidationError("Choose a valid PNG, JPG or WebP image (up to 5 MB).")
    return ContentFile(data, name=f'{uuid4().hex}{ext}')


def validate_pdf(upload):
    if upload.size > PDF_LIMIT:
        raise ValidationError("PDFs must be 10 MB or smaller.")
    data = upload.read(PDF_LIMIT + 1)
    upload.seek(0)
    if (Path(upload.name).suffix.lower() != '.pdf' or not data.startswith(b'%PDF-')
            or b'%%EOF' not in data[-1024:] or len(data) > PDF_LIMIT):
        raise ValidationError("Choose a valid redacted PDF (up to 10 MB).")
    return ContentFile(data, name=f'{uuid4().hex}.pdf')
