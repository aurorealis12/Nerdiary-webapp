from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('library', '0006_reviewlike'),
    ]

    operations = [
        migrations.AddField(
            model_name='musicdetails',
            name='musicbrainz_id',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
    ]
