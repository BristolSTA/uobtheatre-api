from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("productions", "0034_production_digital_programme_link"),
        ("tickets", "0002_convert_concessions_to_ticket_types"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="performanceseatgroup",
            name="price",
        ),
    ]
