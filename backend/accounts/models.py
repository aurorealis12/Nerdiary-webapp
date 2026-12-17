from django.contrib.auth.models import AbstractUser
from django.db import models

from core.uploads import random_name


def avatar_upload_path(instance, filename):
    # A random name: the uploaded file name is neither kept nor shown to anyone (core/uploads.py).
    return random_name("avatars", filename)


class User(AbstractUser):
    """Replaces the `uzytkownik` table. Django handles password hashing."""

    email = models.EmailField(unique=True)
    country = models.CharField(max_length=255, blank=True)
    # Public: other users see it on the profile. The API checks size and format.
    avatar = models.ImageField(upload_to=avatar_upload_path, blank=True)
