from django.db.models.signals import post_delete
from django.dispatch import receiver

from core.uploads import delete_file_of

from .models import Work


@receiver(post_delete, sender=Work)
def delete_cover_file(sender, instance, **kwargs):
    # However the work is deleted: by its author, in the admin, or with the author's account.
    delete_file_of(instance.cover)
