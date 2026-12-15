from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    """Search ignores accents ("mot" finds "Mötley Crüe").

    unaccent is a trusted extension: the database owner can create it without being a
    superuser (PostgreSQL 13+, also on Neon).
    """

    dependencies = [
        ("library", "0011_entry_activity"),
    ]

    operations = [
        UnaccentExtension(),
    ]
