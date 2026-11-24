from pathlib import Path
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile


MAX_PROFILE_PICTURE_BYTES = 5 * 1024 * 1024
MAX_PROFILE_PICTURE_DIMENSION = 4096
MIN_PROFILE_PICTURE_DIMENSION = 64


def _png_dimensions(data):
    if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    if data[12:16] != b"IHDR" or data[-8:-4] != b"IEND":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _jpeg_dimensions(data):
    if len(data) < 12 or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        return None
    offset = 2
    start_of_frame = {
        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
    }
    while offset + 4 <= len(data):
        if data[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]
        offset += 1
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            break
        segment_length = int.from_bytes(data[offset:offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(data):
            break
        if marker in start_of_frame and segment_length >= 7:
            height = int.from_bytes(data[offset + 3:offset + 5], "big")
            width = int.from_bytes(data[offset + 5:offset + 7], "big")
            return width, height
        offset += segment_length
    return None


def validated_profile_picture(upload):
    if not upload:
        raise ValidationError("Pumili muna ng larawan. / Please choose a picture.")
    if upload.size > MAX_PROFILE_PICTURE_BYTES:
        raise ValidationError("Hanggang 5 MB lamang ang larawan. / The picture must be 5 MB or smaller.")

    extension = Path(upload.name).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png"}:
        raise ValidationError("JPG o PNG lamang ang maaaring gamitin. / Please use a JPG or PNG image.")

    data = upload.read(MAX_PROFILE_PICTURE_BYTES + 1)
    upload.seek(0)
    if len(data) > MAX_PROFILE_PICTURE_BYTES:
        raise ValidationError("Hanggang 5 MB lamang ang larawan. / The picture must be 5 MB or smaller.")

    dimensions = _png_dimensions(data)
    image_extension = ".png"
    if dimensions is None:
        dimensions = _jpeg_dimensions(data)
        image_extension = ".jpg"
    if dimensions is None:
        raise ValidationError("Hindi mabasa ang larawan. Pumili ng wastong JPG o PNG. / The picture is invalid. Choose a valid JPG or PNG.")
    if image_extension == ".png" and extension != ".png":
        raise ValidationError("Hindi tugma ang uri ng file. / The file type does not match its contents.")
    if image_extension == ".jpg" and extension not in {".jpg", ".jpeg"}:
        raise ValidationError("Hindi tugma ang uri ng file. / The file type does not match its contents.")

    width, height = dimensions
    if not (MIN_PROFILE_PICTURE_DIMENSION <= width <= MAX_PROFILE_PICTURE_DIMENSION and
            MIN_PROFILE_PICTURE_DIMENSION <= height <= MAX_PROFILE_PICTURE_DIMENSION):
        raise ValidationError("Dapat 64 hanggang 4096 pixels ang larawan. / The picture must be between 64 and 4096 pixels.")

    return ContentFile(data, name=f"{uuid4().hex}{image_extension}")
