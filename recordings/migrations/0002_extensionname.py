from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('recordings', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='ExtensionName',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('extension', models.CharField(help_text='Extension number (e.g. 5011)', max_length=20, unique=True)),
                ('name', models.CharField(help_text='Real name to display instead of the extension number', max_length=100)),
            ],
            options={
                'verbose_name': 'Extension Name',
                'verbose_name_plural': 'Extension Names',
                'ordering': ['extension'],
            },
        ),
    ]
