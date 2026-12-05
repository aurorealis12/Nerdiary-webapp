import uuid
from pathlib import PurePath

from django.contrib.auth.models import AbstractUser
from django.db import models


def avatar_upload_path(instance, filename):
    # A random name: the uploaded file name is neither kept nor shown to anyone.
    return f"avatars/{uuid.uuid4().hex}{PurePath(filename).suffix.lower()}"


class User(AbstractUser):
    """Replaces the `uzytkownik` table. Django handles password hashing."""

    email = models.EmailField(unique=True)
    country = models.CharField(max_length=255, blank=True)
    # Public: other users see it on the profile. The API checks size and format.
    avatar = models.ImageField(upload_to=avatar_upload_path, blank=True)
