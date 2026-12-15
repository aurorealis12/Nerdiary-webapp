from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('library', '0007_musicdetails_musicbrainz_id'),
    ]

    operations = [
        migrations.AddField(
            model_name='work',
            name='cover_url',
            field=models.URLField(blank=True, editable=False, max_length=300),
        ),
    ]
