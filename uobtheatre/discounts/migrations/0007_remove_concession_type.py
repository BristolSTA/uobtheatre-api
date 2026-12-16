import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("discounts", "0006_discountrequirement_ticket_type"),
        ("tickets", "0002_convert_concessions_to_ticket_types"),
        ("bookings", "0013_remove_ticket_concession_type"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="discountrequirement",
            name="concession_type",
        ),
        migrations.AlterField(
            model_name="discountrequirement",
            name="ticket_type",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="discount_requirements",
                to="tickets.tickettype",
            ),
        ),
        migrations.DeleteModel(
            name="ConcessionType",
        ),
    ]
