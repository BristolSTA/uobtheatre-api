import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0012_ticket_offer_price"),
        ("tickets", "0002_convert_concessions_to_ticket_types"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="ticket",
            name="concession_type",
        ),
        migrations.AlterField(
            model_name="ticket",
            name="offer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="tickets",
                to="tickets.ticketoffer",
            ),
        ),
        migrations.AlterField(
            model_name="ticket",
            name="price",
            field=models.PositiveIntegerField(
                help_text="Price of the ticket in pence, set from the offer when the ticket is booked."
            ),
        ),
    ]
