"""Gives covers uploaded before migration 0015 a random name, like new ones get.

Their files kept the name from the user's computer (e.g. a screenshot or a name with a surname),
which was visible in the address. Each such file is copied to `covers/<random>.<format>` and the old
file is deleted. A cover whose file is missing is left as it is. Nothing is undone on the way back.
"""

import io
import re
from pathlib import PurePath

from django.core.files.base import ContentFile
from django.db import migrations, transaction
from PIL import Image, UnidentifiedImageError

from core.uploads import extension_for, random_name

RANDOM_NAME = re.compile(r"^covers/[0-9a-f]{32}\.[a-z0-9]+$")


def rename_old_covers(apps, schema_editor):
    Work = apps.get_model("library", "Work")
    storage = Work._meta.get_field("cover").storage
    for work in Work.objects.exclude(cover="").only("id", "cover"):
        old = work.cover.name
        if RANDOM_NAME.match(old) or not storage.exists(old):
            continue
        with storage.open(old, "rb") as file:
            content = file.read()
        try:
            image_format = Image.open(io.BytesIO(content)).format
        except UnidentifiedImageError:
            image_format = None
        # A format Pillow does not know keeps its old extension; the name is random either way.
        suffix = extension_for(image_format) or PurePath(old).suffix.lower()
        new = storage.save(random_name("covers", f"cover{suffix}"), ContentFile(content))
        Work.objects.filter(pk=work.pk).update(cover=new)
        # Only once the new names are saved: if the migration fails, the old files are still there.
        transaction.on_commit(lambda old=old: storage.delete(old))


class Migration(migrations.Migration):

    dependencies = [
        ("library", "0015_work_cover_random_name"),
    ]

    operations = [
        migrations.RunPython(rename_old_covers, migrations.RunPython.noop),
    ]
