from django.db.models.signals import post_delete
from django.dispatch import receiver

from core.uploads import delete_file_of

from .models import User


@receiver(post_delete, sender=User)
def delete_avatar_file(sender, instance, **kwargs):
    # Accounts are deleted in the admin; the photo must not stay public after that.
    delete_file_of(instance.avatar)
