"""Names of the images users upload (avatars, covers of their own works).

The name the user's computer gave the file is never kept: it may say who they are, and its extension
may not match what is inside. Files get a random name, and the extension comes from the format
Pillow found in the image.
"""

import uuid
from pathlib import PurePath

from PIL import Image

PREFERRED_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}


def extension_for(image_format: str | None) -> str:
    """The file extension for a Pillow format name, e.g. JPEG -> .jpg. Empty when unknown."""
    if not image_format:
        return ""
    if image_format in PREFERRED_EXTENSIONS:
        return PREFERRED_EXTENSIONS[image_format]
    known = sorted(ext for ext, name in Image.registered_extensions().items() if name == image_format)
    return known[0] if known else ""


def name_by_format(uploaded) -> None:
    """Renames an uploaded image (already checked by Django's ImageField) after its real format.

    Call it in the serializer's validation: the storage then sees a name whose extension is right.
    """
    image_format = getattr(getattr(uploaded, "image", None), "format", None)
    uploaded.name = f"image{extension_for(image_format)}"


def random_name(folder: str, filename: str) -> str:
    """`folder/<random>.<extension of filename>`, for `upload_to`."""
    return f"{folder}/{uuid.uuid4().hex}{PurePath(filename).suffix.lower()}"
